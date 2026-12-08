//! Obscuro patch (our team, not upstream Misty): native versions of the pure-Python
//! commit guards in `engine_v2.py` (`_commit_material_check._risk` and
//! `_catastrophe_prune.hv_risk`). Both loop over (candidate move x belief world),
//! apply the move with python-chess semantics, and ask two questions about the
//! resulting board: can the opponent capture our king next ply, and how much material
//! can they win by static exchange. In Python that cost 1 to 2.6 s per move at 96
//! worlds; here it is one call, parallel across candidate moves with rayon.
//!
//! Semantics mirror `gt_cfr._see_gain`, `gt_cfr._max_opponent_material_gain` and
//! `leaf_eval.king_capture_imminent` exactly (checked by
//! `tests/test_obscuro_guards_rust.py` against the Python originals).

use super::*;

/// `gt_cfr._SEE_VAL`, indexed by `role_code` (1 = pawn .. 6 = king).
const SEE_VALS: [i32; 7] = [0, 100, 320, 330, 500, 900, 20000];

#[inline]
fn see_val(r: Role) -> i32 {
    SEE_VALS[role_code(r) as usize]
}

/// python-chess `Board.attackers_mask(color, sq, occupied)`.
#[inline]
fn attackers_bb(board: &ShakBoard, sq: Square, by: Color, occ: Bitboard) -> Bitboard {
    let bq = board.by_piece(by.bishop()) | board.by_piece(by.queen());
    let rq = board.by_piece(by.rook()) | board.by_piece(by.queen());
    (attacks::pawn_attacks(by.other(), sq) & board.by_piece(by.pawn()))
        | (attacks::knight_attacks(sq) & board.by_piece(by.knight()))
        | (attacks::king_attacks(sq) & board.by_piece(by.king()))
        | (attacks::bishop_attacks(sq, occ) & bq)
        | (attacks::rook_attacks(sq, occ) & rq)
}

/// `gt_cfr._see_gain(board, to_sq)` with `board.turn == turn`: least-valuable attacker
/// first (lowest square on ties, like Python's `min` over an ascending SquareSet),
/// recapture by plain piece relocation (python-chess `push` of a non-promoting
/// capture), stand-pat allowed.
fn see_gain(board: &ShakBoard, to: Square, turn: Color) -> i32 {
    let victim = match board.role_at(to) {
        Some(r) => r,
        None => return 0,
    };
    let att = attackers_bb(board, to, turn, board.occupied());
    let mut best: Option<(i32, Square)> = None;
    for s in att {
        let v = see_val(board.role_at(s).expect("attacker square is occupied"));
        if best.map_or(true, |(bv, _)| v < bv) {
            best = Some((v, s));
        }
    }
    let lva = match best {
        Some((_, s)) => s,
        None => return 0,
    };
    let mut nb = board.clone();
    let piece = nb.remove_piece_at(lva).expect("attacker square is occupied");
    nb.set_piece_at(to, piece);
    (see_val(victim) - see_gain(&nb, to, turn.other())).max(0)
}

/// `gt_cfr._max_opponent_material_gain(after, my_color, min_cp)` where `turn` is
/// `after.turn`. A square is a target iff it holds one of `my`'s non-king pieces worth
/// at least `min_cp` and some piece of `turn` attacks it (exactly the squares of
/// `turn`'s pseudo-legal captures of such pieces).
fn max_opp_gain(board: &ShakBoard, my: Color, turn: Color, min_cp: f64) -> i32 {
    let occ = board.occupied();
    let mut best = 0;
    for sq in board.by_color(my) & !board.kings() {
        let r = board.role_at(sq).expect("occupied");
        if (see_val(r) as f64) < min_cp {
            continue;
        }
        if attackers_bb(board, sq, turn, occ).is_empty() {
            continue;
        }
        best = best.max(see_gain(board, sq, turn));
    }
    best
}

/// `leaf_eval.king_capture_imminent(board, ...) is not None`: the side to move
/// attacks the other side's king (python-chess `king()` = highest-square king).
fn king_capture_imminent(board: &ShakBoard, turn: Color) -> bool {
    match (board.by_color(turn.other()) & board.kings()).last() {
        Some(ks) => attackers_bb(board, ks, turn, board.occupied()).any(),
        None => false,
    }
}

/// Per candidate move over the belief worlds: `(used, king_hits, material_hits,
/// loss_sum)`.
///
/// * `used`: worlds where the move is python-chess pseudo-legal.
/// * `king_hits`: worlds where, after the move, the opponent can capture our king.
/// * `material_hits` / `loss_sum`: among the other used worlds, those where
///   `loss = max_opp_gain(after, cp) - value_of_piece_we_captured` satisfies
///   `loss >= cp`, or (`net_floor > 0` and `gross >= cp` and `loss >= net_floor`);
///   `loss_sum` adds up their `loss`.
///
/// `_commit_material_check._risk` is `cp` = FOW_COMMIT_MATERIAL_CP, `net_floor` = 0;
/// `_catastrophe_prune.hv_risk` is `cp` = FOW_HV_PRUNE_CP and its net floor.
#[pyfunction]
pub(crate) fn guard_risk_table(
    fens: Vec<String>,
    moves: Vec<(u8, u8, u8)>,
    persp_white: bool,
    cp: f64,
    net_floor: f64,
) -> PyResult<Vec<(u32, u32, u32, f64)>> {
    let setups: Vec<Setup> = fens
        .iter()
        .map(|f| parse_fen_lenient(f))
        .collect::<PyResult<_>>()?;
    let persp = Color::from_white(persp_white);
    let result = std::panic::catch_unwind(|| {
        let legal: Vec<FxHashSet<(u8, u8, u8)>> = setups
            .par_iter()
            .map(|s| gen_pseudo_legal_moves(s, s.turn).into_iter().collect())
            .collect();
        moves
            .par_iter()
            .map(|&(f, t, p)| {
                let (mut used, mut kf, mut mf, mut em) = (0u32, 0u32, 0u32, 0.0f64);
                if f > 63 || t > 63 {
                    return (0, 0, 0, 0.0);
                }
                let (from, to) = (Square::new(f as u32), Square::new(t as u32));
                for (s, lg) in setups.iter().zip(&legal) {
                    if !lg.contains(&(f, t, p)) || s.board.role_at(from).is_none() {
                        continue;
                    }
                    used += 1;
                    let cap_val = s.board.role_at(to).map_or(0, see_val) as f64;
                    let after = apply_move_to_setup(s, from, to, role_from_int(p));
                    if king_capture_imminent(&after.board, after.turn) {
                        kf += 1;
                        continue;
                    }
                    let gross = max_opp_gain(&after.board, persp, after.turn, cp) as f64;
                    let loss = gross - cap_val;
                    if loss >= cp || (net_floor > 0.0 && gross >= cp && loss >= net_floor) {
                        mf += 1;
                        em += loss;
                    }
                }
                (used, kf, mf, em)
            })
            .collect::<Vec<_>>()
    });
    result.map_err(|_| pyo3::exceptions::PyRuntimeError::new_err("guard_risk_table panicked"))
}
