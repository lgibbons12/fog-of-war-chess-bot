# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental (Dec 8): Misty's exact Rust belief + Stockfish scoring on sampled boards (``misty_sf``).

The combination of three parts that each tested well on their own, minus the parts that
second-guess Stockfish:

- **Belief:** upstream Misty's ``PEnumerator`` (vendored ``fow_chess`` + ``fow_rust``), the
  exact set P of boards consistent with every observation so far, held in Rust. No
  particles, no cap by default; boards are drawn uniformly from P (as Misty does).
- **Move choice (sf_all, ADR 0040):** every legal move is scored on up to ``sf_boards``
  boards from P. Value of move m on board b, from our side, in [0, 1]: 1 if m takes the
  enemy king; 0 if afterwards the enemy can take ours; otherwise the logistic win
  probability of Stockfish's score after ``sf_nodes`` nodes. Score = ``w_mean`` x mean +
  (1 - ``w_mean``) x worst board. Boards are scored whole, one at a time, until the move's
  time budget is spent. When P is small the node count per eval goes up.
- **Known board:** when |P| = 1 the position is known exactly, so Stockfish runs a normal
  timed search and its best move is played (converts won endings; Misty issue #9).
- **Opening book** (``bot/opening_book.py``, from v8): the line's next move is played without
  scoring while it is safe on the sampled boards (king never capturable afterwards; the
  moved piece not hanging on more than ``book_hang`` of them). Saves clock early.

Left out on purpose: Misty's CFR search, v8's deep search, the hidden-danger penalty and
v7's hand-tuned filters (Stockfish's scores already price those risks).

Fallbacks: a visible enemy king that can be taken is always taken. If the belief fails
(P empty: an observation we translated wrongly), the agent plays an observation-only
move for the rest of the game. If Stockfish is missing or dies, material on the sampled
boards is used instead.

Invariants: sees only observation strings and its clock (Stockfish sees only boards from
our own belief); all randomness from ``self.rng``; every move returned is in
``self.tracker.legal_moves()``.
"""
from __future__ import annotations

import math
import os
import sys
import threading
import time
import traceback
from pathlib import Path

import chess

from bot.agent import Agent, NoLegalMoves
from bot.agents.obscuro_agent import ObscuroAgent, _VENDOR
from bot.opening_book import OpeningBook
from bot.stockfish_engine import EngineError, win_probability
from bot.agents.stockfish_agent import IGNORED_STATUS, material, shared_engine

PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9,
                chess.KING: 100}
ENGINE_WAIT = 3.0
LOW_CLOCK = 15.0
REPAIR_POOL = 512
REPAIR_TARGET = 400
AHEAD_CP = 500.0
REP_HEAVY = 0.3
CONVERT_BOARDS = 16
CONVERT_ENEMY = 3
SAFETY_BOARDS = 512
CONVERT_LEAD = 4
CONVERT_NODES = 5000


START_COUNTS = {chess.QUEEN: 1, chess.ROOK: 2, chess.BISHOP: 2, chess.KNIGHT: 2}


def stockfish_ok(board: chess.Board) -> bool:
    """False for boards Stockfish 19 refuses ("Too many pieces"): more pieces than could
    exist given each side's pawns (promotions need a missing pawn), or a bad status."""
    if board.status() & ~IGNORED_STATUS:
        return False
    for color in chess.COLORS:
        pawns = len(board.pieces(chess.PAWN, color))
        extra = sum(max(0, len(board.pieces(t, color)) - n) for t, n in START_COUNTS.items())
        if pawns + extra > 8 or chess.popcount(board.occupied_co[color]) > 16:
            return False
    return True



class FowRulesBoard(chess.Board):
    """chess.Board with the arena's castling rule (ADR 0063): castling needs only the rights, the rook
    and empty squares between; it may start in, pass through or land in check (referee.FowBoard).
    python-chess refuses castling through attacked squares even as a pseudo-legal move, so on every
    belief board where a hidden piece covers f8/g8 (or d1/c1...) our castling was skipped as
    "inconsistent with that board" instead of being scored as a king capture. v13 castled into a hidden
    Bc4 (q7i5634v) with 40% of its belief boards holding that bishop."""

    def generate_castling_moves(self, from_mask=chess.BB_ALL, to_mask=chess.BB_ALL):
        rank = 0 if self.turn == chess.WHITE else 7
        king = chess.square(4, rank)
        if not (from_mask & chess.BB_SQUARES[king]):
            return
        if self.piece_at(king) != chess.Piece(chess.KING, self.turn):
            return
        if self.promoted & chess.BB_SQUARES[king]:
            return
        rights = self.clean_castling_rights()
        for rook_file, target_file, empty_files in [(7, 6, (5, 6)), (0, 2, (1, 2, 3))]:
            rook = chess.square(rook_file, rank)
            target = chess.square(target_file, rank)
            if not (rights & chess.BB_SQUARES[rook] and to_mask & chess.BB_SQUARES[target]):
                continue
            if self.piece_at(rook) != chess.Piece(chess.ROOK, self.turn):
                continue
            if any(self.piece_at(chess.square(f, rank)) for f in empty_files):
                continue
            yield chess.Move(king, target)


def _fow_board(fen: str) -> "FowRulesBoard":
    """A belief board that remembers the FEN it was built from (ADR 0069: the Rust king check reads it)."""
    board = FowRulesBoard(fen)
    board._fen = fen
    return board


# ADR 0069: FOW_PY_PORTS=1 forces the original Python king check and trim (for A/B checks).
_PY_PORTS = bool(os.environ.get("FOW_PY_PORTS"))


class MistySfAgent(Agent):
    """Exact belief (Misty, Rust) + Stockfish scoring + book + known-board search."""

    def __init__(self, side: chess.Color, base: float, increment: float, seed: int | None,
                 strict: bool = False, *, sf_boards: int = 32, sf_nodes: int = 400,
                 max_nodes: int = 2000, w_mean: float = 0.7, book: bool = True,
                 book_hang: float = 0.25, known_search: bool = True, max_move_s: float = 5.0,
                 p_max_size: int | None = 200_000, diag: bool = True, spend: float = 1.0,
                 king_first: bool = False, king_slack: float = 0.02, king_override: float = 0.25,
                 heavy_w_mean: float | None = None, tiebreak: bool = False,
                 rep_penalty: float = 0.02, worst_frac: float | None = None, convert: bool = False,
                 repair_target: int = 0, wide_veto: bool = False, moves_to_go: float = 35.0,
                 fog_endings: bool = False, tm: bool = False, tm_reserve: float = 20.0,
                 tm_ceiling: float = 12.0, tm_close: float = 0.03, sf_threads: int = 1,
                 book_king_boards: int = 0, deepen: bool = False, deepen_top: int = 6,
                 deepen_max_nodes: int = 32000, fog_check: float = 0.0, fog_top: int = 8,
                 fog_boards: int = 24, hedge: int = 0, hedge_below: int = 64,
                 prior_beta: float = 0.0, prior_pool: int = 4, veto_boards: int = 0,
                 tilt: float = 0.0, om: bool = False, om_top: int = 64, om_pool: int = 1000,
                 om_budget: float = 0.5, om_model: int = 0, om_temp: float = 1.0,
                 om_king: int = 0, veto_soft: float = 0.0,
                 veto_margin: float = 0.0, veto_visible: bool = False,
                 king2: int = 0, king2_top: int = 8, trim_model: float = 0.0,
                 guard_clock: float = 0.0, guard_small_clock: float = 45.0, guard_small_cap: int = 200_000,
                 worst_k: int = 0, hang_pawn: float = 0.0, move_scorer: bool = False,
                 blend: tuple | None = None):
        super().__init__(side, base, increment, seed, strict)
        # blend (ADR 0073): (w_mean, w_prob_mean, w_cvar10, hang_pawn) replaces the 0.7/0.3 key with
        # w_mean x mean + w_prob_mean x model-probability-weighted mean + w_cvar10 x prob-weighted CVaR 10%
        # - hang_pawn x hang share (512 uniform boards) x net pawns lost, computed by bot/move_features.py
        # (the same code as the offline study). Repetition penalties carry over. Errors keep the hand key.
        self.blend = tuple(blend) if blend else None
        # om (ADR 0058, stage 1): a linear opponent-position model, trained on arena replays, scores
        # EVERY board in P in Rust (time-boxed at om_budget s); the om_top best of its top om_pool are
        # scored by Stockfish and the rest of the sf_boards come uniformly from P (safety margin).
        # King checks (wide_veto, book) stay uniform.
        self.om_top, self.om_pool, self.om_budget = om_top, om_pool, om_budget
        # Board-selection experiment (ADR 0061): after the om_top best boards, om_model boards are an
        # exact sample without replacement from the rest of P with probability proportional to
        # exp(score / om_temp) (Gumbel-top-k in the Rust scan); the remaining sf_boards are uniform.
        self.om_model, self.om_temp = om_model, om_temp
        # om_king > 0 (ADR 0062): the king-safety checks (wide_veto and the book king check) also run
        # on the om_king boards the opponent model rates most likely, on top of their uniform boards,
        # so the boards where a hidden piece is near our king are covered more often.
        self.om_king = om_king
        # veto_soft > 0 (ADR 0062): wide_veto stops being a hard filter. Each move's key is scaled by
        # (1 - veto_soft x share of the wide boards where it leaves our king capturable) and the best
        # scaled key wins. The hard filter chose Rb2 (2nr57fh8) and Bf5 (cnbwa9qa) into VISIBLE pawns
        # because they had a few fewer king-risk boards than every sound move.
        self.veto_soft = veto_soft
        # veto_margin > 0 (ADR 0063): keep the hard king veto, but only among moves whose key is within
        # veto_margin of the best key; a much worse 'safer' move (Rb2, Bf5) is no longer forced.
        self.veto_margin = veto_margin
        # veto_visible (ADR 0063): keep the hard king veto (the soft one let king captures through:
        # v13 castled into a hidden bishop), but never let it force a move that puts a piece where a
        # VISIBLE enemy piece takes it for free or cheaper (v12's Rb2 and Bf5).
        self.veto_visible = veto_visible
        # king2 > 0 (ADR 0063 addendum): two-move king check. On king2 boards (half model-top, half uniform) count,
        # for each of the king2_top best candidates, the boards where some enemy CHECKING reply leaves us
        # no move that saves the king; among candidates as king-safe as the chosen move (one-move check),
        # play the one with the fewest such boards. v13 lost qvrrk3t0 and ahj33tsz to Rg8 moves that let a
        # hidden queen force the king capture next turn.
        self.king2, self.king2_top = king2, king2_top
        # trim_model > 0 (ADR 0066): when |P| passes the cap, keep the trim_model share of the cap that
        # the opponent model ranks highest and fill the rest uniformly from the other boards, instead of
        # a uniform trim. v13 lost the true board to the uniform trim in ahj33tsz / r65rwdjw.
        self.trim_model = trim_model
        self._trim_cap = None
        # guard_clock > 0 (ADR 0068): v15 lost tn0r416f on time because belief updates on huge lists
        # (plus the model trim) ran outside the move budget. Below guard_clock s left: no model trim
        # (uniform Rust trim at the cap). Below guard_small_clock s: shrink P to guard_small_cap BEFORE
        # each update, so the expansion itself stays cheap.
        self.guard_clock, self.guard_small_clock, self.guard_small_cap = guard_clock, guard_small_clock, guard_small_cap
        self._clock_left = 180.0
        self._base_cap = p_max_size
        self._om_w = None
        self._om_mem = None
        if om:
            from bot import opp_model
            model = opp_model.OppModel.load()
            if model is None:
                print("misty_sf: opp model missing; uniform boards", file=sys.stderr, flush=True)
            else:
                self._om_w = model.w
                self._om_mem = opp_model.SquareMemory()
        # tilt > 0 (ADR 0056): like prior_beta, but the weight is exp(tilt x threat), threat = attacks
        # by hidden enemy pieces on our king's zone + 0.5 x on our pieces (uniform P underrates threats).
        self.tilt = tilt
        # veto_boards > 512 (ADR 0056): wide_veto's king check gets a second pass on this many boards.
        self.veto_boards = veto_boards
        # prior_beta > 0 (ADR 0056): draw prior_pool x sf_boards boards uniformly from P, then keep
        # sf_boards of them with weight exp(beta x sum of log placement odds of hidden enemy
        # pieces), placement odds from the public-arena table bot/data/rebuild_prior.json.
        self.prior_beta, self.prior_pool = prior_beta, prior_pool
        self._place = None
        if prior_beta > 0.0:
            self._place = self._load_placement()
        # hedge > 0 (ADR 0056): once the belief cap has fired, a small belief may be wrong (the
        # true board can be dropped by the cap); add ``hedge`` one-move-off copies of each sampled
        # board when fewer than ``hedge_below`` boards remain.
        self.hedge, self.hedge_below = hedge, hedge_below
        # Dec 8 overnight variants (ADR 0056): deepen = spend time left after every sampled
        # board is scored re-scoring the top ``deepen_top`` moves at doubled node counts;
        # fog_check = penalty weight for moves after which the enemy has a check our next
        # observation would not show (checker square not attacked by any of our pieces).
        self.deepen, self.deepen_top, self.deepen_max_nodes = deepen, deepen_top, deepen_max_nodes
        self.fog_check, self.fog_top, self.fog_boards = fog_check, fog_top, fog_boards
        # > 0: a book move must also leave our king safe on up to this many belief boards
        # (all of them when the belief is smaller), not just the 32 sampled ones.
        self.book_king_boards = book_king_boards
        self.sf_threads = sf_threads
        if str(_VENDOR) not in sys.path:
            sys.path.insert(0, str(_VENDOR))
        from fow_chess.observation import Observation
        from fow_chess.p_enum.enumerator import PEnumerator
        import random
        self._Observation = Observation
        self.enum = PEnumerator(side, max_size=p_max_size, rng=random.Random(self.rng.getrandbits(64)),
                                use_rust_state=True)
        self.sample_rng = random.Random(self.rng.getrandbits(64))
        if self.trim_model > 0.0 and self._om_w is not None and p_max_size:
            self._trim_cap = p_max_size
            self.enum.max_size = None  # the agent trims (see _model_trim)
        self.book = OpeningBook(side, random.Random(self.rng.getrandbits(64))) if book else None
        self.sf_boards, self.sf_nodes, self.max_nodes = sf_boards, sf_nodes, max_nodes
        self.w_mean, self.book_hang = w_mean, book_hang
        self.known_search, self.max_move_s, self.diag = known_search, max_move_s, diag
        self.failed = False
        self.repairs = 0
        self.spend, self.king_first, self.king_slack = spend, king_first, king_slack
        self.king_override, self.heavy_w_mean = king_override, heavy_w_mean
        self.tiebreak, self.rep_penalty, self.worst_frac = tiebreak, rep_penalty, worst_frac
        # ADR 0070: worst_k > 0 = the worst term is the mean of the move's worst worst_k boards (overrides
        # worst_frac). hang_pawn > 0 = soft hanging penalty: key -= hang_pawn x (share of SAFETY_BOARDS
        # uniform boards where the moved piece can be taken undefended or by a cheaper piece) x (its
        # value minus a visible piece it captures, in pawns). The same uniform boards feed the king check.
        self.worst_k, self.hang_pawn = worst_k, hang_pawn
        # move_scorer (ADR 0071): LightGBM ranking trees (bot/data/move_scorer.json, NumPy) replace the
        # w_mean key; scores are min-max scaled to [0, 1] per position so the soft king veto works as
        # before. Any error, or missing weights, falls back to the hand key.
        self._om_last = None
        self._ms = None
        if move_scorer:
            from bot.move_scorer import TreeScorer
            self._ms = TreeScorer.load()
            if self._ms is None:
                print("misty_sf: move_scorer weights missing; hand score", file=sys.stderr, flush=True)
        self.history: dict[str, int] = {}
        self.convert = convert
        self.repair_target = repair_target
        self.wide_veto = wide_veto
        self.moves_to_go = moves_to_go
        self.fog_endings = fog_endings
        self.tm, self.tm_reserve, self.tm_ceiling, self.tm_close = tm, tm_reserve, tm_ceiling, tm_close
        self._hard = 0.0
        self.last_keys: dict = {}
        self.last_rawmean: dict = {}
        self._raw = 0.0
        self._prev_view: str | None = None
        self._observe_seconds = 0.0
        self._own_start = 16
        self.stats: dict = {}
        self.counts = {"book": 0, "known": 0, "scored": 0, "fallback": 0, "king": 0}
        self.engine = None
        self._engine_retry_ply = 0
        self._engine_ready = None
        self._engine_thread: threading.Thread | None = threading.Thread(target=self._start_engine,
                                                                        daemon=True)
        self._engine_thread.start()

    # -- engine ---------------------------------------------------------------
    def _start_engine(self) -> None:
        if self.sf_threads > 1:
            # Own engine with more threads (the shared one is single-threaded).
            from bot.stockfish_engine import Stockfish, find_binary
            path = find_binary()
            try:
                self._engine_ready = Stockfish(path, threads=self.sf_threads, hash_mb=64) if path else None
            except Exception:
                self._engine_ready = None
            return
        engine = shared_engine()
        if engine is not None:
            try:
                engine._send("ucinewgame")
                engine._send("isready")
                engine._wait_for("readyok")
            except EngineError:
                engine = None
        self._engine_ready = engine

    def _engine_lost(self, error: Exception) -> None:
        import bot.agents.stockfish_agent as sfa
        print(f"misty_sf: engine error {error} at ply {self.ply}", file=sys.stderr, flush=True)
        if self.engine is not None:
            self.engine.close()
        sfa._ENGINE = None
        self.engine = shared_engine()

    # -- belief ---------------------------------------------------------------
    _observation = ObscuroAgent._observation

    def observe(self, obs: str) -> None:
        super().observe(obs)
        if self._om_mem is not None:
            self._om_mem.update(obs, self.ply)
        if self.ply > 0 and not self.failed:
            after_own = ((self.ply - 1) % 2 == 0) == self.side
            t0 = time.perf_counter()
            try:
                ob = self._observation(obs, after_own)
                if after_own:
                    own = "".join(f"{sq}{c}" for sq, c in enumerate(obs)
                                  if c not in "?-" and c.isupper() == self.side)
                    self.history[own] = self.history.get(own, 0) + 1
                prev = self.enum.sample_root_fens(n=REPAIR_POOL, rng=self.sample_rng)
                use_model_trim = self._trim_cap is not None
                if self.guard_clock > 0 and self._base_cap:
                    left = self._clock_left - self._observe_seconds
                    if left < self.guard_small_clock:
                        use_model_trim = False
                        self.enum.max_size = min(self._base_cap, self.guard_small_cap)
                        if self.enum.size > self.enum.max_size:
                            self.enum._rust_downsample()
                    elif left < self.guard_clock:
                        use_model_trim = False
                        self.enum.max_size = self._base_cap
                    else:
                        self.enum.max_size = None if self._trim_cap is not None else self._base_cap
                try:
                    if after_own:
                        self.enum.update_own_move(self.last_move, ob)
                    else:
                        self.enum.update_opp_move(ob)
                    if use_model_trim:
                        self._model_trim()
                except RuntimeError:
                    # P emptied: the true board was dropped by the |P| cap earlier (or a
                    # translation slip). Rebuild P from repaired copies of the old sample.
                    self._repair(prev, obs, after_own)
            except Exception:
                self._fail("observe")
            self._observe_seconds += time.perf_counter() - t0
        self._prev_view = obs

    def _model_trim(self) -> None:
        """Cap |P| at ``_trim_cap``: the opponent model's top ``trim_model`` share, the rest uniform
        from the remaining boards. Falls back to the enumerator's uniform trim if anything fails."""
        cap = self._trim_cap
        size = self.enum.size
        if size <= cap:
            return
        t0 = time.perf_counter()
        try:
            import fow_rust
            from bot.opp_model import move_table
            ps = self.enum._pstate
            table = move_table(self._om_w, self.tracker.current, self._om_mem, self.side, self.ply)
            k = int(cap * self.trim_model)
            idx, _, scanned = ps.score_top_k(table, k, 0.0)
            keep = list(idx)
            taken = set(keep)
            need = cap - len(keep)
            rng = self.sample_rng
            if _PY_PORTS or not hasattr(ps, "retain_indices"):
                while need > 0:
                    extra = [i for i in rng.sample(range(size), min(size, need + need // 2 + 1000))
                             if i not in taken][:need]
                    taken.update(extra)
                    keep.extend(extra)
                    need = cap - len(keep)
                fens = ps.get_by_index(keep)
                self.enum._pstate = fow_rust.PEnumState(list(fens))
            else:
                # ADR 0069: the same random draws as above (same rng calls), filtered with numpy,
                # and the kept worlds selected inside Rust (no FEN round trip).
                import numpy as np
                taken_mask = np.zeros(size, dtype=bool)
                taken_mask[np.asarray(keep, dtype=np.int64)] = True
                while need > 0:
                    draw = np.asarray(rng.sample(range(size), min(size, need + need // 2 + 1000)), dtype=np.int64)
                    extra = draw[~taken_mask[draw]][:need]
                    taken_mask[extra] = True
                    keep.extend(extra.tolist())
                    need = cap - len(keep)
                ps.retain_indices(keep)
            self.enum.downsample_count += 1
            self.enum.last_was_downsampled = True
            print(f"misty_sf: model trim |P| {size} -> {len(keep)} (model {k}, scanned {scanned}) "
                  f"in {time.perf_counter() - t0:.2f}s", file=sys.stderr, flush=True)
        except Exception as error:
            print(f"misty_sf: model trim failed ({error!r}); uniform trim", file=sys.stderr, flush=True)
            self.enum.max_size = cap
            self.enum._rust_downsample()
            self.enum.max_size = None

    def _repair(self, prev: list[str], view: str, after_own: bool) -> None:
        """Reseed P with old-sample boards forced to agree with ``view``.

        Each old board: our move is applied (after our ply), then every visible square is
        set exactly as observed. Enemy pieces displaced from now-visible squares move to a
        random hidden empty square (material is kept); a missing enemy king is put on one.
        Approximate (no longer exact), but the game goes on with a sensible belief.
        """
        import fow_rust
        from fow_chess.p_enum.fen import belief_fen
        enemy = not self.side
        hidden = [sq for sq, c in enumerate(view) if c == "?"]
        fens: set[str] = set()
        for fen in prev:
            board = FowRulesBoard(fen)
            if after_own:
                move = self.last_move
                if board.is_pseudo_legal(move):
                    board.push(move)
                else:
                    board.turn = enemy
            else:
                board.turn = self.side
            displaced = []
            for sq, c in enumerate(view):
                if c == "?":
                    continue
                old = board.piece_at(sq)
                if old is not None and old.color == enemy and (c == "-" or chess.Piece.from_symbol(c) != old):
                    displaced.append(old)
                new = None if c == "-" else chess.Piece.from_symbol(c)
                if new is not None and new.color == enemy and new != old:
                    # The seen piece came from a hidden square: take one such piece from there.
                    for src in board.pieces(new.piece_type, enemy):
                        if view[src] == "?":
                            board.remove_piece_at(src)
                            break
                board.set_piece_at(sq, new)
            for sq in chess.SQUARES:  # our own pieces are exactly the visible ones
                piece = board.piece_at(sq)
                if piece is not None and piece.color == self.side and view[sq] == "?":
                    board.remove_piece_at(sq)
            free = [sq for sq in hidden if board.piece_at(sq) is None]
            self.sample_rng.shuffle(free)
            if board.king(enemy) is None and not any(p.piece_type == chess.KING for p in displaced):
                displaced.append(chess.Piece(chess.KING, enemy))
            ok = True
            for piece in sorted(displaced, key=lambda p: p.piece_type != chess.KING):
                spots = [sq for sq in free if not (piece.piece_type == chess.PAWN
                                                   and chess.square_rank(sq) in (0, 7))]
                if not spots:
                    ok = ok and piece.piece_type != chess.KING
                    continue
                board.set_piece_at(spots[0], piece)
                free.remove(spots[0])
            if not ok or board.king(enemy) is None or board.king(self.side) is None:
                continue
            board.castling_rights = board.clean_castling_rights()
            board.ep_square = None
            fens.add(belief_fen(board))
        if not fens:
            raise RuntimeError("repair produced no boards")
        # Jitter: the old sample was wrong somewhere hidden, so add variants with hidden enemy
        # pieces moved to other hidden empty squares (kings and pawns too, one rank at most for pawns).
        base = sorted(fens)
        per = max(0, -(-self.repair_target // len(base)) - 1) if self.repair_target else 0
        for fen in base:
            for _ in range(per):
                board = FowRulesBoard(fen)
                movable = [sq for sq in chess.SQUARES if view[sq] == "?" and board.color_at(sq) == enemy]
                free = [sq for sq in hidden if board.piece_at(sq) is None]
                for sq in movable:
                    if not free or self.sample_rng.random() > 0.35:
                        continue
                    piece = board.piece_at(sq)
                    spots = [t for t in free if not (piece.piece_type == chess.PAWN and (
                        chess.square_rank(t) in (0, 7) or chess.square_file(t) != chess.square_file(sq)))]
                    if not spots:
                        continue
                    to = self.sample_rng.choice(spots)
                    board.remove_piece_at(sq)
                    board.set_piece_at(to, piece)
                    free.remove(to)
                    free.append(sq)
                board.castling_rights = board.clean_castling_rights()
                board.ep_square = None
                if board.king(enemy) is not None:
                    fens.add(belief_fen(board))
        self.enum._pstate = fow_rust.PEnumState(sorted(fens))
        if getattr(self.enum, "_bottomk", False) and self.enum.max_size is not None:
            self.enum._pstate.set_bottomk_cap(self.enum.max_size)
        self.repairs += 1
        print(f"misty_sf: belief repaired at ply {self.ply} ({len(fens)} boards)", file=sys.stderr, flush=True)

    def _fail(self, where: str) -> None:
        print(f"misty_sf: belief failed in {where}; observation-only moves from now on",
              file=sys.stderr, flush=True)
        traceback.print_exc(file=sys.stderr)
        if self.strict:
            raise
        self.failed = True

    def _boards(self, n: int) -> list[chess.Board]:
        fens = self.enum.sample_root_fens(n=n, rng=self.sample_rng)
        boards = [_fow_board(f) for f in fens]
        return [b for b in boards if b.turn == self.side]

    # -- time -----------------------------------------------------------------
    def _budget(self, remaining: float) -> float:
        if remaining < LOW_CLOCK:
            return max(0.05, remaining / 60.0)
        return max(0.2, min(self.max_move_s, (remaining - 10.0) / self.moves_to_go + 0.8 * self.increment))

    def _tm_budget(self, remaining: float, moves: list[chess.Move]) -> tuple[float, float]:
        """(soft, hard) seconds for this move. Base = (remaining - reserve) / expected moves left
        + increment; x0.3 on forced moves (<= 2 legal), up to x2 when critical (many boards,
        our king possibly attacked now); the hard limit (used to keep scoring while the top two
        moves are close) is 3x base, under the ceiling and a third of the spare clock."""
        n = self.ply // 2
        left = max(15.0, 45.0 - 0.4 * n)
        spare = remaining - self.tm_reserve
        if spare < 10.0:
            base = max(0.05, (remaining - 5.0) / 40.0)
            return base, base
        base = spare / left + self.increment
        if len(moves) <= 2:
            return 0.3 * base, 0.3 * base
        crit = 1.0
        try:
            if self.enum.size > 2000:
                crit += 0.5
            sample = self._boards(32)
            hit = sum(1 for b in sample if b.king(self.side) is not None
                      and b.is_attacked_by(not self.side, b.king(self.side)))
            if hit:
                crit += 1.0
        except Exception:
            pass
        soft = min(base * min(crit, 2.0), self.tm_ceiling, spare / 3.0)
        hard = min(base * 3.0, self.tm_ceiling, spare / 3.0)
        self.stats["tm"] = (round(base, 2), round(crit, 1))
        return soft, max(soft, hard)

    # -- move choice ----------------------------------------------------------
    def _select(self, remaining: float) -> chess.Move:
        started = time.perf_counter()
        moves = self.tracker.legal_moves()
        if not moves:
            raise NoLegalMoves()
        if self._engine_thread is not None:
            self._engine_thread.join(timeout=ENGINE_WAIT)
            if not self._engine_thread.is_alive():
                self.engine = self._engine_ready
                self._engine_thread = None
        elif self.engine is None and self.ply >= self._engine_retry_ply:
            # No engine (failed to start or died): try again in the background every 6 plies
            # (arena game pv4hte4u, v11, was played without Stockfish from the first move).
            import bot.agents.stockfish_agent as sfa
            sfa._ENGINE_FAILED = False
            self._engine_retry_ply = self.ply + 6
            self._engine_thread = threading.Thread(target=self._start_engine, daemon=True)
            self._engine_thread.start()
            print(f"misty_sf: no engine at ply {self.ply}; restarting it", file=sys.stderr, flush=True)
        view = self.tracker.current
        self.stats = {}
        move, how = None, ""
        for m in moves:  # a visible enemy king we can take ends the game
            if view[m.to_square] == ("k" if self.side else "K"):
                move, how = m, "king"
                break
        budget = self._budget(remaining)
        deadline = started + budget * self.spend
        self._hard = deadline
        if self.tm and not self.failed:
            soft, hard = self._tm_budget(remaining, moves)
            budget, deadline, self._hard = soft, started + soft, started + hard
        if move is None and not self.failed:
            try:
                move, how = self._belief_move(view, moves, remaining, deadline)
            except Exception:
                if self.strict:
                    raise
                traceback.print_exc(file=sys.stderr)
                move = None
        if move not in moves:
            move, how = ObscuroAgent._fallback(self, moves), "fallback"
        if self.book is not None:
            self.book.played_move(move)
        self.counts[how] = self.counts.get(how, 0) + 1
        if self.diag:
            print(f"MSF ply={self.ply} t={time.perf_counter() - started:.2f} bud={budget:.2f} "
                  f"rem={remaining:.1f} obs={self._observe_seconds:.2f} P={self.enum.size} "
                  f"how={how} move={move.uci()} {self.stats}", file=sys.stderr, flush=True)
        self._observe_seconds = 0.0
        self._clock_left = remaining - (time.perf_counter() - started) + self.increment
        return move

    def _belief_move(self, view: str, moves: list[chess.Move], remaining: float,
                     deadline: float) -> tuple[chess.Move | None, str]:
        size = self.enum.size
        if self.book is not None and self.book.open:
            boards = self._boards(32)
            book_move = self._book_move(view, moves, boards)
            if book_move is not None:
                return book_move, "book"
        if self.convert and self.engine is not None and remaining > LOW_CLOCK:
            move = self._convert_move(moves, deadline)
            if move is not None:
                return move, "convert"
        if size == 1 and self.known_search and self.engine is not None and remaining > LOW_CLOCK:
            board = self._boards(1)
            if board and stockfish_ok(board[0]):
                ms = int(max(50.0, min(3.0, deadline - time.perf_counter()) * 1000))
                try:
                    uci = self.engine.best_move(board[0].fen(), ms)
                except EngineError as error:
                    self._engine_lost(error)
                    uci = None
                if uci is not None:
                    move = chess.Move.from_uci(uci)
                    if move in moves:
                        return move, "known"
        return self._scored_move(moves, deadline, size), "scored"

    # -- converting won endings (v4) -------------------------------------------
    def _repeats(self, board: chess.Board, move: chess.Move) -> int:
        """How often our own placement after ``move`` has already occurred after our moves."""
        if not board.is_pseudo_legal(move):
            return 0
        after = board.copy(stack=False)
        after.push(move)
        return self.history.get(self._placement(after), 0)

    def _ms_keys(self, keys: dict, moves: list, boards: list, rows: list, raws: list, uniform: list,
                 size: int) -> None:
        """Replace ``keys`` by the learned scorer's scores (ADR 0071), scaled to [0, 1] per position."""
        import numpy as np
        from bot.move_features import featurize
        from bot.opp_model import move_table
        t0 = time.perf_counter()
        ms = [m for m in moves if m in keys]
        cols = [moves.index(m) for m in ms]
        V = np.array([[np.nan if row[j] is None else row[j] for j in cols] for row in rows], np.float64)
        R = np.array([[raw[j] for j in cols] for raw in raws], np.float64)
        if self._om_w is not None and size > len(boards) and self._om_last is not None:
            table, plin, top_n = self._om_last
        else:
            table = move_table(self._om_w, self.tracker.current, self._om_mem, self.side, self.ply) \
                if self._om_w is not None else None
            plin, top_n = None, 0
        code = {None: 0}
        for c, pt in enumerate('PNBRQK'):
            code[pt] = c + 1
            code[pt.lower()] = c + 7

        def lin_of(b):
            if table is None:
                return 0.0
            return sum(table[sq * 13 + code[p.symbol()]] for sq, p in b.piece_map().items())

        lin = np.array([lin_of(b) for b in boards])
        if plin is None:
            plin = list(lin)
        plin = np.asarray(plin, np.float64)
        mx = plin.max()
        ru = self._risk_many(uniform, ms)
        kk = hk = k2 = h2 = np.zeros(len(ms))
        if self._ms is not None and size > SAFETY_BOARDS and table is not None:
            kidx, _, _ = self.enum._pstate.score_top_k(table, min(2000, size), self.om_budget)
            kb = [_fow_board(f) for f in self.enum._pstate.get_by_index(list(kidx))]
            kb = [b for b in kb if b.turn == self.side]
            rk, rk2 = self._risk_many(kb, ms), self._risk_many(kb[:200], ms)
            kk = np.array([rk[m][0] for m in ms]); hk = np.array([rk[m][1] for m in ms])
            k2 = np.array([rk2[m][0] for m in ms]); h2 = np.array([rk2[m][1] for m in ms])
        view = self.tracker.current
        pt = lambda c: 0 if c in "?-" else chess.Piece.from_symbol(c).piece_type
        r = dict(V=V, R=R, lin=lin, top=np.arange(len(boards)) < (top_n if size > len(boards) else 0),
                 pool_lse=float(mx + math.log(np.exp(plin - mx).sum())), pool_min=float(plin.min()),
                 pool_k=len(plin), size=size, ply=self.ply, nu=len(uniform),
                 ku=np.array([ru[m][0] for m in ms]), hu=np.array([ru[m][1] for m in ms]),
                 kk=kk, hk=hk, k200=k2, h200=h2,
                 piece=np.array([pt(view[m.from_square]) for m in ms]),
                 took=np.array([pt(view[m.to_square]) for m in ms]))
        X, hand, _ = featurize(r)
        if self.blend:
            from bot.move_features import FEATS
            f = {k: X[:, i].astype(np.float64) for i, k in enumerate(FEATS)}
            a, b, c, hp = self.blend
            bl = a * f['mean'] + b * f['pmean'] + c * f['pcvar10'] - hp * f['hang_net_u'] * 9
            for m, v, h in zip(ms, bl, hand):
                keys[m] = float(v) + (keys[m] - float(h))   # keep the repetition penalty already applied
            self.stats["blend"] = round(time.perf_counter() - t0, 3)
            if not getattr(self, "_blend_said", False):
                self._blend_said = True
                print(f"misty_sf: blend key on ({len(ms)} moves, {self.stats['blend']} s)", file=sys.stderr, flush=True)
            return
        sc = self._ms.predict(X)
        lo, hi = float(sc.min()), float(sc.max())
        span = hi - lo if hi > lo else 1.0
        for m, v in zip(ms, sc):
            keys[m] = (float(v) - lo) / span
        self.stats["ms"] = round(time.perf_counter() - t0, 3)

    def _risk_many(self, boards: list[chess.Board], moves) -> dict:
        """``{move: self._risk(boards, move)}`` for every move, in one Rust call (ADR 0069) when every
        board carries its FEN; otherwise the Python loop. Same numbers either way."""
        moves = list(moves)
        if not _PY_PORTS and moves:
            fens = [getattr(b, "_fen", None) for b in boards]
            if all(f is not None for f in fens):
                try:
                    import fow_rust
                    out = fow_rust.king_hang_table(
                        fens, [(m.from_square, m.to_square, m.promotion or 0) for m in moves],
                        self.side == chess.WHITE)
                    return {m: tuple(r) for m, r in zip(moves, out)}
                except Exception as error:
                    print(f"misty_sf: rust king check failed ({error!r}); python", file=sys.stderr, flush=True)
        return {m: self._risk(boards, m) for m in moves}

    def _risk(self, boards: list[chess.Board], move: chess.Move) -> tuple[int, int]:
        """(boards where ``move`` leaves our king capturable, boards where the moved piece can be
        taken while undefended or by a cheaper piece)."""
        king_bad = hang = 0
        for b in boards:
            if not b.is_pseudo_legal(move):
                continue
            piece = b.piece_at(move.from_square)
            after = b.copy(stack=False)
            after.push(move)
            king = after.king(self.side)
            if king is None or after.is_attacked_by(after.turn, king):
                king_bad += 1
                continue
            if piece is not None and piece.piece_type != chess.KING:
                attackers = after.attackers(after.turn, move.to_square)
                if attackers:
                    cheapest = min(PIECE_VALUES[after.piece_type_at(q)] for q in attackers)
                    if not after.attackers(self.side, move.to_square) or cheapest < PIECE_VALUES[piece.piece_type]:
                        hang += 1
        return king_bad, hang

    @staticmethod
    def _resets(board: chess.Board, move: chess.Move) -> bool:
        """True for pawn moves and captures (they reset the 50-move counter)."""
        return board.piece_type_at(move.from_square) == chess.PAWN or board.piece_at(move.to_square) is not None

    def _convert_move(self, moves: list[chess.Move], deadline: float) -> chess.Move | None:
        """Few boards and a clear material lead on every one: Stockfish's full-search moves on
        each board are the candidates, scored on every board with deep node counts; rank by
        (worst-board win chance, mean raw score incl. mate distance), never repeating twice."""
        boards = self._boards(CONVERT_BOARDS)
        def won(b: chess.Board) -> bool:
            enemy = chess.popcount(b.occupied_co[not self.side]) - 1
            return stockfish_ok(b) and material(b, self.side) >= CONVERT_LEAD and enemy <= CONVERT_ENEMY
        if not boards or not all(won(b) for b in boards):
            return None
        per = max(0.03, min(1.0, (deadline - time.perf_counter()) * 0.4 / len(boards)))
        cands: list[chess.Move] = []
        try:
            for board in boards:
                uci = self.engine.best_move(board.fen(), int(per * 1000))
                move = chess.Move.from_uci(uci) if uci else None
                if move in moves and move not in cands:
                    cands.append(move)
        except EngineError as error:
            self._engine_lost(error)
            return None
        if not cands:
            return None
        # Always also consider every pawn move and capture when the 50-move counter is high.
        halfmove = max(b.halfmove_clock for b in boards)
        if halfmove >= 60:
            cands += [m for m in moves if m not in cands and self._resets(boards[0], m)]
        # King safety over many more boards than Stockfish searched: a king step next to a hidden
        # enemy king on an unsampled board loses at once (seen in KR vs K tests).
        wide = self._boards(SAFETY_BOARDS)
        risk = self._risk_many(wide, cands)
        if min(r[0] for r in risk.values()) > 0:  # every engine move risks the king: widen the pool
            rest = self._risk_many(wide, [m for m in moves if m not in risk])
            for m in moves:
                if m not in risk:
                    risk[m] = rest[m]
                    if risk[m][0] == 0:
                        cands.append(m)
        floor = min(risk[m] for m in cands) if cands else None
        cands = [m for m in cands if risk[m] <= floor]
        best, best_key = None, None
        cache: dict = {}
        for m in cands:
            values, raws = [], []
            for board in boards:
                v = self._value(board, m, CONVERT_NODES if time.perf_counter() < deadline else 2000, cache)
                if v is not None:
                    values.append(v)
                    raws.append(self._raw)
            if not values:
                continue
            count = self._repeats(boards[0], m)
            if count >= 2:
                continue  # a third repetition would draw a won game
            key = (round(min(values), 3) - REP_HEAVY * count, sum(raws) / len(raws))
            if best_key is None or key > best_key:
                best, best_key = m, key
        self.stats = {"boards": len(boards), "cands": len(cands), "halfmove": halfmove,
                      "key": None if best_key is None else (best_key[0], round(best_key[1]))}
        return best

    # -- Stockfish scoring (sf_all) -------------------------------------------
    def _value(self, board: chess.Board, move: chess.Move, nodes: int, cache: dict) -> float | None:
        """Win probability for us after ``move`` on ``board``; also sets ``self._raw`` to an
        unclamped score (centipawns, mates as +-(10000 - plies), king capture +-20000) used to
        break ties between moves whose win probabilities saturate at 1 (or 0)."""
        self._raw = 0.0
        if not board.is_pseudo_legal(move):
            return None  # this board disagrees with our view of our own moves; skip it
        captured = board.piece_at(move.to_square)
        if captured is not None and captured.piece_type == chess.KING:
            self._raw = 20000.0
            return 1.0
        after = board.copy(stack=False)
        after.push(move)
        king = after.king(self.side)
        if king is None or after.is_attacked_by(after.turn, king):
            self._raw = -20000.0
            return 0.0
        if after.king(after.turn) is None:
            self._raw = 20000.0
            return 1.0
        if self.fog_endings:
            # Fog-of-war endings (2026 result): K+Q vs K and K+R+R vs K are forced wins, K+R vs K
            # is not. Never underpromote; don't steer into K+R vs a bare king.
            if move.promotion is not None and move.promotion != chess.QUEEN:
                self._raw = -100.0
                return 0.3
            ours = after.occupied_co[self.side]
            if (chess.popcount(after.occupied_co[not self.side]) == 1 and chess.popcount(ours) == 2
                    and after.pieces(chess.ROOK, self.side)):
                self._raw = 300.0
                return 0.6
        if self.engine is None or not stockfish_ok(after):
            self._raw = 100.0 * (material(after, self.side) - self._best_capture(after))
            return win_probability(self._raw)
        fen = after.fen()
        if fen not in cache:
            try:
                cache[fen] = -self.engine.evaluate(fen, nodes)
            except EngineError as error:
                self._engine_lost(error)
                self._raw = 100.0 * material(after, self.side)
                return win_probability(self._raw)
        self._raw = cache[fen]
        return win_probability(self._raw)

    @staticmethod
    def _best_capture(after: chess.Board) -> float:
        """No-engine fallback (ADR 0057): the most material the side to move in ``after`` (the
        enemy) wins with one capture, counting the capturer as lost when the square is defended.
        Replaces plain material, which let v11 play Qxd7 into Bxd7 when Stockfish was missing."""
        best = 0.0
        mover = after.turn
        for move in after.generate_pseudo_legal_captures():
            victim = after.piece_at(move.to_square)
            if victim is None or victim.color == mover:
                continue
            gain = PIECE_VALUES[victim.piece_type] if victim.piece_type != chess.KING else 0
            if after.is_attacked_by(not mover, move.to_square):
                gain -= PIECE_VALUES[after.piece_type_at(move.from_square)]
            best = max(best, gain)
        return float(best)

    def _placement(self, board: chess.Board) -> str:
        """Our own pieces on ``board`` (the repetition key: we always see all of them)."""
        return "".join(f"{sq}{board.piece_at(sq).symbol()}" for sq in chess.SquareSet(board.occupied_co[self.side]))

    def _scored_move(self, moves: list[chess.Move], deadline: float, size: int) -> chess.Move | None:
        if len(moves) == 1:
            return moves[0]
        if self._om_w is not None:
            boards = self._om_boards(self.sf_boards, deadline)
        elif self.tilt > 0.0 or (self.prior_beta > 0.0 and self._place is not None):
            boards = self._prior_boards(self.sf_boards)
        else:
            boards = self._boards(self.sf_boards)
        if not boards:
            return None
        if (self.hedge and size < self.hedge_below
                and getattr(self.enum, "downsample_count", 0) > 0):
            boards = boards + self._hedge_boards(boards)
            self.stats["hedge"] = len(boards)
        nodes = self.sf_nodes
        if len(boards) < 16:
            nodes = min(self.max_nodes, int(self.sf_nodes * 16 / len(boards)))
        if self.tm:
            nodes = int(nodes * max(1.0, min(2.5, (deadline - time.perf_counter()) / 3.0)))
        if time.perf_counter() > deadline - 0.05 or deadline - time.perf_counter() < 0.3:
            nodes = max(50, nodes // 4)
        cache: dict = {}
        rows: list[list[float | None]] = []
        raws: list[list[float]] = []
        spent = 0.0
        pending = list(boards)

        def score_until(until: float) -> None:
            nonlocal spent
            while pending:
                now = time.perf_counter()
                if rows and (now >= until or now + spent / len(rows) > until):
                    break
                board = pending.pop(0)
                row, raw = [], []
                for m in moves:
                    row.append(self._value(board, m, nodes, cache))
                    raw.append(self._raw)
                rows.append(row)
                raws.append(raw)
                spent += time.perf_counter() - now

        score_until(deadline)
        if self.tm and pending and self._hard > time.perf_counter() + 0.2:
            # Close call between the top two moves (by plain 0.7/0.3 score): keep scoring boards.
            def quick(j: int) -> float:
                col = [row[j] for row in rows if row[j] is not None]
                return self.w_mean * sum(col) / len(col) + (1 - self.w_mean) * min(col) if col else -1.0
            top = sorted((quick(j) for j in range(len(moves))), reverse=True)
            if len(top) > 1 and top[0] - top[1] < self.tm_close:
                score_until(self._hard)
                self.stats["extended"] = True
        if self.deepen and not pending and rows:
            self._deepen(moves, boards[:len(rows)], rows, raws, nodes, deadline)
        heavy = {m for m in moves if boards[0].piece_type_at(m.from_square) in (chess.QUEEN, chess.ROOK)}
        keys, losses, rawmean = {}, {}, {}
        for j, m in enumerate(moves):
            column = [row[j] for row in rows if row[j] is not None]
            if not column:
                continue
            w = self.heavy_w_mean if (m in heavy and self.heavy_w_mean is not None) else self.w_mean
            if self.worst_k > 0:
                k = min(len(column), self.worst_k)
                worst = sum(sorted(column)[:k]) / k
            elif self.worst_frac is None:
                worst = min(column)
            else:
                k = max(1, round(len(column) * self.worst_frac))
                worst = sum(sorted(column)[:k]) / k
            keys[m] = w * sum(column) / len(column) + (1 - w) * worst
            if self.tiebreak:
                rawcol = [raw[j] for row, raw in zip(rows, raws) if row[j] is not None]
                rawmean[m] = sum(rawcol) / len(rawcol)
                after = boards[0].copy(stack=False)
                if after.is_pseudo_legal(m):
                    after.push(m)
                    keys[m] -= self.rep_penalty * self.history.get(self._placement(after), 0)
            losses[m] = sum(1 for v in column if v == 0.0) / len(column)
        if self.fog_check > 0.0 and keys:
            self._fog_penalty(keys, boards[:len(rows)])
        uniform_wide = None
        if self.hang_pawn > 0.0 and keys:
            uniform_wide = self._boards(SAFETY_BOARDS)
            if uniform_wide:
                view = self.tracker.current
                hang = self._risk_many(uniform_wide, list(keys))
                n_u = len(uniform_wide)
                for m in keys:
                    moved = PIECE_VALUES.get(chess.Piece.from_symbol(view[m.from_square]).piece_type, 0) \
                        if view[m.from_square] not in "?-" else 0
                    tgt = view[m.to_square]
                    took = PIECE_VALUES.get(chess.Piece.from_symbol(tgt).piece_type, 0) if tgt not in "?-" else 0
                    keys[m] -= self.hang_pawn * (hang[m][1] / n_u) * max(0, moved - took)
                self.stats["hang"] = n_u
        if (self._ms is not None or self.blend) and keys and len(keys) > 1:
            try:
                uniform_wide = uniform_wide or self._boards(SAFETY_BOARDS)
                self._ms_keys(keys, moves, boards[:len(rows)], rows, raws, uniform_wide, size)
            except Exception as error:
                print(f"misty_sf: move_scorer failed ({error!r}); hand score", file=sys.stderr, flush=True)
        pool = list(keys)
        if self.king_first and pool:
            # King safety first: keep the moves whose chance of leaving our king capturable
            # is within king_slack of the lowest, unless an excluded move scores far better.
            low = min(losses.values())
            safe = [m for m in pool if losses[m] <= low + self.king_slack]
            top = max(pool, key=lambda m: keys[m])
            if top not in safe and keys[top] < max(keys[m] for m in safe) + self.king_override:
                pool = safe
        if self.convert and keys and rawmean and max(rawmean.values()) >= AHEAD_CP:
            # Ahead: a repeated position is a lost win (threefold draw), and so is the 50-move rule.
            halfmove = max(b.halfmove_clock for b in boards)
            for m in keys:
                count = self._repeats(boards[0], m)
                keys[m] -= REP_HEAVY * count + (1.0 if count >= 2 else 0.0)
                if halfmove >= 40 and self._resets(boards[0], m):
                    keys[m] += 0.02 if halfmove < 80 else 0.3
        if self.tiebreak:
            # Saturated win probabilities (won endings): rank near-ties by the raw score.
            best = max(pool, key=lambda m: (round(keys[m], 3), rawmean.get(m, 0.0))) if pool else None
        else:
            best = max(pool, key=lambda m: keys[m]) if pool else None
        if self.wide_veto and best is not None and size > len(boards):
            # Our king's safety checked on many more boards than were scored (drawn with the same
            # weighting as the scored boards when tilt / prior are on).
            if self.tilt > 0.0 or (self.prior_beta > 0.0 and self._place is not None):
                wide = self._prior_boards(SAFETY_BOARDS)
            else:
                wide = self._om_king_boards(uniform_wide or self._boards(SAFETY_BOARDS))
            king_risk = {m: r[0] for m, r in self._risk_many(wide, pool).items()}
            low = min(king_risk.values())
            if self.veto_margin > 0.0:
                top_key = keys[best]
                near = [m for m in pool if keys[m] >= top_key - self.veto_margin]
                low_n = min(king_risk[m] for m in near)
                pick = max((m for m in near if king_risk[m] == low_n),
                           key=lambda m: (round(keys[m], 3), rawmean.get(m, 0.0)))
                if pick != best:
                    self.stats["margin_veto"] = (best.uci(), pick.uci(), king_risk[best], king_risk[pick])
                best = pick
            elif self.veto_soft > 0.0:
                nw = max(1, len(wide))
                scaled = {m: keys[m] * max(0.0, 1.0 - self.veto_soft * king_risk[m] / nw) for m in pool}
                pick = max(pool, key=lambda m: (round(scaled[m], 3), rawmean.get(m, 0.0)))
                if pick != best:
                    self.stats["soft_veto"] = (best.uci(), pick.uci(), king_risk[best], king_risk[pick], nw)
                best = pick
            elif self.veto_visible and king_risk[best] > low:
                ok = [m for m in pool if not self._visible_hang(boards[0], m)] or pool
                low_v = min(king_risk[m] for m in ok)
                if king_risk[best] > low_v:
                    safe = [m for m in ok if king_risk[m] == low_v]
                    pick = max(safe, key=lambda m: (round(keys[m], 3), rawmean.get(m, 0.0)))
                    self.stats["vis_veto"] = (best.uci(), pick.uci(), king_risk[best], low_v)
                    best = pick
            elif king_risk[best] > low:
                safe = [m for m in pool if king_risk[m] == low]
                best = max(safe, key=lambda m: (round(keys[m], 3), rawmean.get(m, 0.0)))
            if self.veto_boards > SAFETY_BOARDS and size > SAFETY_BOARDS:
                # Second, wider pass: the top 8 of the 512-board-safest moves on veto_boards boards
                # (all of P when smaller); fewest king-capturable boards first, then the score.
                safe = sorted((m for m in pool if king_risk[m] == low),
                              key=lambda m: (round(keys[m], 3), rawmean.get(m, 0.0)), reverse=True)[:8]
                wider = self._boards(self.veto_boards)
                risk2 = {m: r[0] for m, r in self._risk_many(wider, safe).items()}
                low2 = min(risk2.values())
                best = max((m for m in safe if risk2[m] == low2),
                           key=lambda m: (round(keys[m], 3), rawmean.get(m, 0.0)))
                self.stats["veto2"] = (len(wider), low2)
        if self.king2 > 0 and best is not None and len(pool) > 1 and time.perf_counter() < self._hard + 1.0:
            t0 = time.perf_counter()
            half = self.king2 // 2
            k2b = self._boards(half)
            if self._om_w is not None and self.om_king > 0:
                saved = self.om_king
                self.om_king = half
                k2b = self._om_king_boards(k2b)
                self.om_king = saved
            ranked = sorted(pool, key=lambda m: (round(keys[m], 3), rawmean.get(m, 0.0)), reverse=True)
            cands = [best] + [m for m in ranked if m != best][:self.king2_top - 1]
            if self.veto_visible:
                cands = [best] + [m for m in cands[1:] if not self._visible_hang(boards[0], m)]
            base = self._risk(k2b, best)[0]
            bad = {}
            for m in cands:
                if m is not best and self._risk(k2b, m)[0] > base:
                    continue
                bad[m] = sum(1 for b in k2b if self._king2_bad(b, m))
                if time.perf_counter() > t0 + 2.0:
                    break
            if bad and bad.get(best, 0) > 0:
                low2 = min(bad.values())
                if bad[best] > low2:
                    pick = max((m for m in bad if bad[m] == low2),
                               key=lambda m: (round(keys[m], 3), rawmean.get(m, 0.0)))
                    self.stats["king2"] = (best.uci(), pick.uci(), bad[best], low2, len(k2b))
                    best = pick
            self.stats["king2_t"] = round(time.perf_counter() - t0, 2)
        best_key = keys.get(best)
        self.last_keys, self.last_rawmean = keys, rawmean
        self.stats.update({"boards": len(rows), "nodes": nodes, "evals": len(cache),
                      "best": round(best_key or 0.0, 3)})
        return best

    def _deepen(self, moves: list[chess.Move], boards: list[chess.Board], rows: list, raws: list,
                nodes: int, deadline: float) -> None:
        """Every sampled board is scored and time is left: re-score the current top
        ``deepen_top`` moves (by the plain w_mean score) on the same boards at doubled node
        counts, board by board, until the deadline. All top moves are re-scored together on a
        board, so on any one board they are always compared at the same depth. Mutates
        ``rows`` / ``raws`` in place."""
        passes = 0
        while time.perf_counter() < deadline - 0.1 and nodes < self.deepen_max_nodes:
            def quick(j: int) -> float:
                col = [row[j] for row in rows if row[j] is not None]
                return self.w_mean * sum(col) / len(col) + (1 - self.w_mean) * min(col) if col else -1.0
            top = sorted(range(len(moves)), key=quick, reverse=True)[:self.deepen_top]
            nodes *= 2
            cache: dict = {}
            done = 0
            for i, board in enumerate(boards):
                if time.perf_counter() >= deadline:
                    break
                for j in top:
                    v = self._value(board, moves[j], nodes, cache)
                    rows[i][j] = v
                    raws[i][j] = self._raw
                done += 1
            passes += 1
            if done < len(boards):
                break
        self.stats["deepen"] = (passes, nodes)

    @staticmethod
    def _load_placement() -> tuple[list[int], list[list[list[float]]]] | None:
        """(edges, logodds[bucket][type][square]) from the rebuild-prior table, summed over the
        starting type, add-0.5 smoothed, as log(p / (1/64)); squares from the owner's (White's) side."""
        import json
        import math
        path = Path(__file__).resolve().parent.parent / "data" / "rebuild_prior.json"
        try:
            data = json.loads(path.read_text())
        except OSError:
            return None
        table = []
        for bucket in data["counts"]:
            per_type = []
            for t in range(6):
                row = [sum(origin[t][sq] for origin in bucket) + 0.5 for sq in range(64)]
                total = sum(row)
                per_type.append([math.log(64.0 * x / total) for x in row])
            table.append(per_type)
        return list(data["edges"]), table

    def _prior_boards(self, n: int) -> list[chess.Board]:
        """Up to ``n`` boards, chosen from ``prior_pool x n`` uniform draws from P with weight
        exp(beta x sum over hidden enemy pieces of the placement log-odds), without replacement
        (Efraimidis-Spirakis keys from ``sample_rng``). With P no larger than n, returns P's sample."""
        import bisect
        import math
        pool = self._boards(n * self.prior_pool)
        if len(pool) <= n:
            return pool
        logodds = None
        if self.prior_beta > 0.0 and self._place is not None:
            edges, table = self._place
            logodds = table[bisect.bisect_right(edges, self.ply)]
        view = self.tracker.current
        enemy = not self.side
        keyed = []
        for board in pool:
            score = 0.0
            king = board.king(self.side)
            zone = (chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king]) if king is not None else 0
            ours = board.occupied_co[self.side]
            for sq in chess.SquareSet(board.occupied_co[enemy]):
                if view[sq] != "?":
                    continue
                if logodds is not None:
                    own_sq = sq if enemy == chess.WHITE else chess.square_mirror(sq)
                    score += self.prior_beta * logodds[board.piece_type_at(sq) - 1][own_sq]
                if self.tilt > 0.0:
                    att = int(board.attacks(sq))
                    score += self.tilt * (chess.popcount(att & zone) + 0.5 * chess.popcount(att & ours))
            w = math.exp(min(50.0, score))
            u = self.sample_rng.random()
            keyed.append((u ** (1.0 / w) if w > 0 else 0.0, board))
        keyed.sort(key=lambda kb: kb[0], reverse=True)
        self.stats["prior"] = (round(self.prior_beta, 2), self.tilt)
        return [b for _, b in keyed[:n]]

    def _om_boards(self, n: int, deadline: float | None = None) -> list[chess.Board]:
        """``n`` boards for Stockfish: the ``om_top`` boards of P the opponent model rates most likely
        (every board of P scored in Rust, unless the ``om_budget`` time box runs out first), then
        uniform draws from P for the rest, without duplicates. Plain uniform when P has at most
        ``n`` boards or the scan fails. The scan gets at most ``om_budget`` s and 15% of the time left
        before ``deadline``; a cut-short scan covers a spread-out part of P. Deterministic given
        ``sample_rng`` unless the time box cuts the scan."""
        size = self.enum.size
        if size <= n:
            return self._boards(n)
        try:
            from bot.opp_model import move_table
            t0 = time.perf_counter()
            table = move_table(self._om_w, self.tracker.current, self._om_mem, self.side, self.ply)
            box = self.om_budget
            if deadline is not None:
                box = min(box, max(0.02, 0.15 * (deadline - time.perf_counter())))
            picked: list[int] = []
            scanned = 0
            if self.om_top > 0:
                idx, plin, scanned = self.enum._pstate.score_top_k(table, min(self.om_pool, size), box)
                picked = list(idx[:self.om_top])
                self._om_last = (table, [float(x) for x in plin], len(picked))   # move_scorer features (ADR 0071)
            if self.om_model > 0:
                taken = set(picked)
                k = min(size, self.om_model + len(picked))
                gidx, _, scanned2 = self.enum._pstate.score_top_k(
                    table, k, box, self.sample_rng.getrandbits(63), float(self.om_temp))
                scanned = max(scanned, scanned2)
                extra = [i for i in gidx if i not in taken][:self.om_model]
                picked += extra
            fens = list(self.enum._pstate.get_by_index(picked)) if picked else []
            self.stats["om"] = (len(fens), scanned, round(time.perf_counter() - t0, 3))
        except Exception as error:
            print(f"misty_sf: opp model scan failed ({error!r}); uniform boards", file=sys.stderr, flush=True)
            return self._boards(n)
        seen = set(fens)
        for fen in self.enum.sample_root_fens(n=n, rng=self.sample_rng):
            if len(fens) >= n:
                break
            if fen not in seen:
                seen.add(fen)
                fens.append(fen)
        boards = [_fow_board(f) for f in fens]
        return [b for b in boards if b.turn == self.side]

    def _om_king_boards(self, uniform: list[chess.Board]) -> list[chess.Board]:
        """``uniform`` plus the ``om_king`` boards the opponent model ranks highest (no duplicates).
        Unchanged when the model is off, P is small or the scan fails."""
        size = self.enum.size
        if self.om_king <= 0 or self._om_w is None or size <= len(uniform):
            return uniform
        try:
            from bot.opp_model import move_table
            t0 = time.perf_counter()
            table = move_table(self._om_w, self.tracker.current, self._om_mem, self.side, self.ply)
            idx, _, _ = self.enum._pstate.score_top_k(table, min(self.om_king, size), self.om_budget)
            fens = list(self.enum._pstate.get_by_index(list(idx)))
        except Exception as error:
            print(f"misty_sf: om king scan failed ({error!r})", file=sys.stderr, flush=True)
            return uniform
        seen = {b.fen() for b in uniform}
        extra = [_fow_board(f) for f in fens if f not in seen]
        extra = [b for b in extra if b.turn == self.side]
        self.stats["om_king"] = (len(extra), round(time.perf_counter() - t0, 3))
        return uniform + extra

    def _king2_bad(self, board: chess.Board, move: chess.Move) -> bool:
        """True when, after ``move`` on ``board``, the enemy has a checking reply after which every one
        of our moves leaves our king capturable (and none captures the enemy king)."""
        if not board.is_pseudo_legal(move):
            return False
        after = board.copy(stack=False)
        after.push(move)
        king = after.king(self.side)
        if king is None or after.is_attacked_by(not self.side, king) or after.king(not self.side) is None:
            return False  # the one-move check already counts it / we already won
        for reply in list(after.generate_pseudo_legal_moves()):
            if after.piece_type_at(reply.to_square) == chess.KING:
                continue
            nxt = after.copy(stack=False)
            nxt.push(reply)
            k = nxt.king(self.side)
            if k is None or not nxt.is_attacked_by(not self.side, k):
                continue
            escaped = False
            for ours in nxt.generate_pseudo_legal_moves():
                if nxt.piece_type_at(ours.to_square) == chess.KING:
                    escaped = True
                    break
                t = nxt.copy(stack=False)
                t.push(ours)
                kk = t.king(self.side)
                if kk is not None and not t.is_attacked_by(not self.side, kk):
                    escaped = True
                    break
            if not escaped:
                return True
        return False

    def _visible_hang(self, board: chess.Board, move: chess.Move) -> bool:
        """True when ``move`` puts the moved piece (not the king) on a square that a visible enemy
        piece attacks, and it is undefended there or the cheapest visible attacker is worth less."""
        view = self.tracker.current
        if not board.is_pseudo_legal(move):
            return False
        piece = board.piece_at(move.from_square)
        if piece is None or piece.piece_type == chess.KING:
            return False
        after = board.copy(stack=False)
        after.push(move)
        att = [q for q in after.attackers(not self.side, move.to_square) if view[q] not in "?-"]
        if not att:
            return False
        cheapest = min(PIECE_VALUES[after.piece_type_at(q)] for q in att)
        return not after.attackers(self.side, move.to_square) or cheapest < PIECE_VALUES[piece.piece_type]

    def _hedge_boards(self, boards: list[chess.Board]) -> list[chess.Board]:
        """For each board, up to ``hedge`` copies where one hidden enemy piece (not the king)
        made a different quiet move to another hidden empty square: the boards the belief would
        hold had the opponent's unseen move been different. Squares seen in our current view are
        never changed, so every copy still matches the current observation."""
        view = self.tracker.current
        enemy = not self.side
        out: list[chess.Board] = []
        for board in boards:
            probe = board.copy(stack=False)
            probe.turn = enemy
            options = [m for m in probe.generate_pseudo_legal_moves()
                       if view[m.from_square] == "?" and view[m.to_square] == "?"
                       and probe.piece_type_at(m.from_square) != chess.KING
                       and probe.piece_at(m.to_square) is None and m.promotion is None]
            self.sample_rng.shuffle(options)
            for m in options[:self.hedge]:
                copy = board.copy(stack=False)
                piece = copy.piece_at(m.from_square)
                copy.remove_piece_at(m.from_square)
                copy.set_piece_at(m.to_square, piece)
                copy.castling_rights = copy.clean_castling_rights()
                out.append(copy)
        return out

    def _fog_penalty(self, keys: dict, boards: list[chess.Board]) -> None:
        """Subtract ``fog_check`` x (fraction of boards on which, after our move, some enemy
        move attacks our king from a square none of our pieces attacks) from the top
        ``fog_top`` moves' keys. Such a check would not show in our next observation, which is
        how most arena games are lost. Moves outside the top are left alone."""
        sample = boards[:self.fog_boards]
        if not sample:
            return
        enemy = not self.side
        top = sorted(keys, key=lambda m: keys[m], reverse=True)[:self.fog_top]
        hits = {}
        for m in top:
            n = hidden = 0
            for b in sample:
                if not b.is_pseudo_legal(m):
                    continue
                after = b.copy(stack=False)
                after.push(m)
                king = after.king(self.side)
                if king is None or after.king(enemy) is None:
                    continue
                n += 1
                for reply in after.generate_pseudo_legal_moves():
                    if after.piece_type_at(reply.from_square) == chess.KING:
                        continue
                    nxt = after.copy(stack=False)
                    nxt.push(reply)
                    k = nxt.king(self.side)
                    if k is None:
                        continue
                    checkers = nxt.attackers(enemy, k)
                    if checkers and not any(nxt.is_attacked_by(self.side, q) for q in checkers):
                        hidden += 1
                        break
            if n:
                hits[m] = hidden / n
                keys[m] -= self.fog_check * hits[m]
        if hits:
            self.stats["fog"] = round(max(hits.values()), 2)

    # -- opening book ---------------------------------------------------------
    def _book_move(self, view: str, moves: list[chess.Move], boards: list[chess.Board]) -> chess.Move | None:
        from bot.safety import attackers_of
        book = self.book
        cands = book.candidates(moves)
        if not cands or not boards:
            return None
        own = str.isupper if self.side else str.islower
        count = sum(1 for c in view if c not in "-?" and own(c))
        if count < self._own_start:
            book.close("lost_piece")
            return None
        for sq, c in enumerate(view):
            if c not in "-?" and own(c) and attackers_of(list(view), sq, self.side)[0]:
                book.close("visible_threat")
                return None
        king_boards = self._om_king_boards(self._boards(self.book_king_boards)) if self.book_king_boards > 0 else []
        for move in cands:
            if self._book_safe(move, boards) and self._king_safe_on(move, king_boards):
                return move
        book.close("unsafe")
        return None

    def _king_safe_on(self, move: chess.Move, boards: list[chess.Board]) -> bool:
        """True when ``move`` leaves our king uncapturable on every board where it is legal."""
        for board in boards:
            if not board.is_pseudo_legal(move):
                continue
            after = board.copy(stack=False)
            after.push(move)
            king = after.king(self.side)
            if king is None or after.is_attacked_by(not self.side, king):
                return False
        return True

    def _book_safe(self, move: chess.Move, boards: list[chess.Board]) -> bool:
        hanging = 0
        for board in boards:
            if not board.is_pseudo_legal(move):
                return False
            piece = board.piece_at(move.from_square)
            after = board.copy(stack=False)
            after.push(move)
            king = after.king(self.side)
            if king is None or after.is_attacked_by(not self.side, king):
                return False
            attackers = after.attackers(not self.side, move.to_square)
            if attackers:
                defended = bool(after.attackers(self.side, move.to_square))
                cheapest = min(PIECE_VALUES[after.piece_at(s).piece_type] for s in attackers)
                if not defended or cheapest < PIECE_VALUES[piece.piece_type]:
                    hanging += 1
        return hanging <= self.book_hang * len(boards)
