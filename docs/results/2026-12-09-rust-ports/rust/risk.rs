//! ADR 0069 (our team, not upstream Misty): native copy of `MistySfAgent._risk`
//! (bot/agents/misty_sf_agent.py). For each candidate move, over the belief boards:
//! skip boards where the move is not python-chess pseudo-legal (with the arena castling
//! rule of `FowRulesBoard`), apply it with python-chess `push` semantics, then count
//!   * king_bad: our king is missing or attacked by the side to move;
//!   * hang (only when the king is safe and the mover is not the king): the destination is
//!     attacked by the opponent, and either we do not defend it or the cheapest attacker is
//!     worth less than the moved piece (PIECE_VALUES 1/3/3/5/9/100).
//! Python's version cost ~2.5 s per move at 2,500 boards; this is one call, parallel over
//! moves with rayon. Checked against the Python original on replayed belief boards
//! (docs/results/2026-12-09-rust-ports/).

use super::*;

#[inline]
fn pv(r: Role) -> u32 {
    match r {
        Role::Pawn => 1,
        Role::Knight => 3,
        Role::Bishop => 3,
        Role::Rook => 5,
        Role::Queen => 9,
        Role::King => 100,
    }
}

/// python-chess `Board.attackers_mask(by, sq)` (occupancy = all pieces).
#[inline]
fn attackers(board: &ShakBoard, sq: Square, by: Color) -> Bitboard {
    let occ = board.occupied();
    let bq = board.by_piece(by.bishop()) | board.by_piece(by.queen());
    let rq = board.by_piece(by.rook()) | board.by_piece(by.queen());
    (attacks::pawn_attacks(by.other(), sq) & board.by_piece(by.pawn()))
        | (attacks::knight_attacks(sq) & board.by_piece(by.knight()))
        | (attacks::king_attacks(sq) & board.by_piece(by.king()))
        | (attacks::bishop_attacks(sq, occ) & bq)
        | (attacks::rook_attacks(sq, occ) & rq)
}

#[inline]
fn backrank(c: Color) -> Rank {
    if c == Color::White { Rank::First } else { Rank::Eighth }
}

/// `FowRulesBoard.generate_castling_moves` membership for the move king e-file -> `to`,
/// with python-chess `clean_castling_rights` (standard chess).
fn fow_castle(s: &Setup, from: Square, to: Square) -> bool {
    let b = &s.board;
    let turn = s.turn;
    let rank = backrank(turn);
    let king = Square::from_coords(File::E, rank);
    if from != king || b.piece_at(king) != Some(Piece { color: turn, role: Role::King }) {
        return false;
    }
    for (rook_file, target_file, empties) in [
        (File::H, File::G, &[File::F, File::G][..]),
        (File::A, File::C, &[File::B, File::C, File::D][..]),
    ] {
        let rook = Square::from_coords(rook_file, rank);
        let target = Square::from_coords(target_file, rank);
        if to != target || !s.castling_rights.contains(rook) {
            continue;
        }
        if b.piece_at(rook) != Some(Piece { color: turn, role: Role::Rook }) {
            continue;
        }
        if empties.iter().any(|&f| b.piece_at(Square::from_coords(f, rank)).is_some()) {
            continue;
        }
        return true;
    }
    false
}

/// python-chess `is_pseudo_legal(Move(from, to, promo))` on a `FowRulesBoard`.
/// Returns the (possibly chess960-converted) destination when pseudo-legal.
fn pseudo_legal(s: &Setup, from: Square, to: Square, promo: Option<Role>) -> Option<Square> {
    let b = &s.board;
    let turn = s.turn;
    let piece = b.piece_at(from)?;
    if piece.color != turn {
        return None;
    }
    if let Some(_) = promo {
        if piece.role != Role::Pawn {
            return None;
        }
        let last = if turn == Color::White { Rank::Eighth } else { Rank::First };
        if to.rank() != last {
            return None;
        }
    }
    let mut to = to;
    if piece.role == Role::King {
        // _from_chess960 (standard chess): e1h1 -> e1g1, e1a1 -> e1c1 (and rank 8),
        // when a king (of either colour) stands on e1 / e8.
        if promo.is_none() {
            let kings = b.kings();
            if from == Square::E1 && kings.contains(Square::E1) {
                if to == Square::H1 { to = Square::G1 } else if to == Square::A1 { to = Square::C1 }
            } else if from == Square::E8 && kings.contains(Square::E8) {
                if to == Square::H8 { to = Square::G8 } else if to == Square::A8 { to = Square::C8 }
            }
            if fow_castle(s, from, to) {
                return Some(to);
            }
        }
    }
    if b.by_color(turn).contains(to) {
        return None;
    }
    if piece.role == Role::Pawn {
        let last = if turn == Color::White { Rank::Eighth } else { Rank::First };
        let promo_ok = if to.rank() == last {
            matches!(promo, Some(Role::Queen) | Some(Role::Rook) | Some(Role::Bishop) | Some(Role::Knight))
        } else {
            promo.is_none()
        };
        let occ = b.occupied();
        let enemy = b.by_color(turn.other());
        // captures
        if attacks::pawn_attacks(turn, from).contains(to) && enemy.contains(to) {
            return if promo_ok { Some(to) } else { None };
        }
        let up: i32 = if turn == Color::White { 8 } else { -8 };
        let f = from as i32;
        // single push
        if to as i32 == f + up && !occ.contains(to) {
            return if promo_ok { Some(to) } else { None };
        }
        // double push: lands on rank 4 (white) / 5 (black), both squares empty
        let dbl_rank = if turn == Color::White { Rank::Fourth } else { Rank::Fifth };
        if to as i32 == f + 2 * up && to.rank() == dbl_rank && promo.is_none() {
            let mid = Square::new((f + up) as u32);
            if !occ.contains(mid) && !occ.contains(to) {
                return Some(to);
            }
            return None;
        }
        // en passant (generate_pseudo_legal_ep)
        if let Some(ep) = s.ep_square {
            let cap_rank = if turn == Color::White { Rank::Fifth } else { Rank::Fourth };
            if to == ep && promo.is_none() && !occ.contains(ep)
                && attacks::pawn_attacks(turn.other(), ep).contains(from)
                && from.rank() == cap_rank
            {
                return Some(to);
            }
        }
        return None;
    }
    if attacks::attacks(from, piece, b.occupied()).contains(to) {
        Some(to)
    } else {
        None
    }
}

/// python-chess `push` of a pseudo-legal move: the board after it (pieces only).
fn push(s: &Setup, from: Square, to: Square, promo: Option<Role>) -> ShakBoard {
    let mut nb = s.board.clone();
    let piece = nb.piece_at(from).expect("pseudo-legal move has a piece");
    let df = (from.file() as i32 - to.file() as i32).abs();
    if piece.role == Role::King && df > 1 {
        let rank = from.rank();
        let (rook_from, rook_to) = if (to.file() as u32) > (from.file() as u32) {
            (Square::from_coords(File::H, rank), Square::from_coords(File::F, rank))
        } else {
            (Square::from_coords(File::A, rank), Square::from_coords(File::D, rank))
        };
        nb.discard_piece_at(from);
        nb.discard_piece_at(rook_from);
        nb.set_piece_at(to, piece);
        nb.set_piece_at(rook_to, Piece { color: piece.color, role: Role::Rook });
        return nb;
    }
    if piece.role == Role::Pawn && df == 1 && !s.board.occupied().contains(to) {
        // en passant: the captured pawn stands on the mover's rank, destination file
        nb.discard_piece_at(Square::from_coords(to.file(), from.rank()));
    }
    nb.discard_piece_at(from);
    nb.set_piece_at(to, Piece { color: piece.color, role: promo.unwrap_or(piece.role) });
    nb
}

/// `(king_bad, hang)` for one move on one board, or None when not pseudo-legal.
fn one(s: &Setup, us: Color, from: Square, to: Square, promo: Option<Role>) -> Option<(bool, bool)> {
    let to = pseudo_legal(s, from, to, promo)?;
    let piece = s.board.piece_at(from)?;
    let after = push(s, from, to, promo);
    let opp = s.turn.other(); // after.turn
    match (after.by_color(us) & after.kings()).last() {
        None => return Some((true, false)),
        Some(k) => {
            if attackers(&after, k, opp).any() {
                return Some((true, false));
            }
        }
    }
    if piece.role != Role::King {
        let att = attackers(&after, to, opp);
        if att.any() {
            let cheapest = att.into_iter().map(|q| pv(after.role_at(q).expect("attacker"))).min().unwrap();
            if attackers(&after, to, us).is_empty() || cheapest < pv(piece.role) {
                return Some((false, true));
            }
        }
    }
    Some((false, false))
}

/// For each move `(from, to, promo)` (promo: python-chess piece type, 0 = none) over the
/// boards: `(king_bad, hang)` counts exactly as `MistySfAgent._risk`.
#[pyfunction]
pub(crate) fn king_hang_table(
    fens: Vec<String>,
    moves: Vec<(u8, u8, u8)>,
    side_white: bool,
) -> PyResult<Vec<(u32, u32)>> {
    let setups: Vec<Setup> = fens.iter().map(|f| parse_fen_lenient(f)).collect::<PyResult<_>>()?;
    let us = Color::from_white(side_white);
    let result = std::panic::catch_unwind(|| {
        moves
            .par_iter()
            .map(|&(f, t, p)| {
                if f > 63 || t > 63 {
                    return (0u32, 0u32);
                }
                let (from, to) = (Square::new(f as u32), Square::new(t as u32));
                let promo = role_from_int(p);
                let (mut kb, mut hg) = (0u32, 0u32);
                for s in &setups {
                    if let Some((k, h)) = one(s, us, from, to, promo) {
                        if k { kb += 1 } else if h { hg += 1 }
                    }
                }
                (kb, hg)
            })
            .collect::<Vec<_>>()
    });
    result.map_err(|_| pyo3::exceptions::PyRuntimeError::new_err("king_hang_table panicked"))
}
