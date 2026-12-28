"""Plays a policy trained by ai.native.train on the regular Python engine.

Only what the seat may see leaves the game state: its own hand, rivers, melds (another
player's concealed kong is passed without its tile), flowers and declarations.
"""

from __future__ import annotations

import numpy as np
import torch

from ai.native import N_ACTIONS, dims, lib
from ai.native.net import load_policy
from engine import tiles
from engine.actions import Action, ActionType, encode_action
from engine.game import GameState, Phase
from engine.hand import MeldType

_PHASES = {Phase.DISCARD: 0, Phase.RESPONSE: 1, Phase.ROB_KONG: 2}
_MELDS = {MeldType.CHI: 0, MeldType.PON: 1, MeldType.MING_KONG: 2, MeldType.ADD_KONG: 3,
          MeldType.AN_KONG: 4}
_CALLS = {"PON": 1, "CHI_LOW": 2, "CHI_MID": 3, "CHI_HIGH": 4}
_OFFERS = {ActionType.HU: 1, ActionType.PON: 2, ActionType.KONG: 4, ActionType.CHI_LOW: 8,
           ActionType.CHI_MID: 16, ActionType.CHI_HIGH: 32}


def _safe_tiles(s: GameState) -> list[int]:
    """Bit masks of tiles let through since each player's hand last changed."""
    safe, declared = [0] * 4, [False] * 4
    for ev in s.events:
        if ev["type"] not in ("DISCARD", "TING"):
            continue
        p = ev["player"]
        if not declared[p]:
            safe[p] = 0
        declared[p] |= ev["type"] == "TING"
        safe = [m | 1 << ev["tile"] for m in safe]
    return safe


def encode_view(s: GameState, seat: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(tile planes, scalars, legal mask), identical to the features used in training."""
    own_turn = s.phase is Phase.DISCARD
    ld, rob = s.last_discard or (-1, -1), s.rob_kong or (-1, -1)
    call = s.after_call or ("", 0)
    offers = sum(_OFFERS.get(a.type, 0) for a in s.pending_responses.get(seat, []))
    a = [seat, _PHASES[s.phase], s.turn, s.dealer, s.round_wind, s.dealer_streak,
         s.last_draw if own_turn and s.last_draw is not None else -1, *ld, *rob,
         _CALLS.get(call[0], 0), call[1], int(s.no_self_win), int(s.any_call),
         int(s.pass_lock[seat]), int(s.pon_lock[seat]), int(s.earth_ting[seat]),
         int(s.passed_win[seat]), offers, s.drawable(), *tiles.to_counts(s.hands[seat])]
    for p in range(4):
        a += [int(s.declared_ting[p]), len(s.discards[p]), *s.discards[p], len(s.flowers[p]),
              *s.flowers[p], len(s.melds[p])]
        for m in s.melds[p]:
            hidden = m.type is MeldType.AN_KONG and p != seat
            a += [_MELDS[m.type], 0 if hidden else m.base_tile]
    flat, safe = np.array(a, np.int32), np.array(_safe_tiles(s), np.uint64)
    planes, scalars, _, _ = dims()
    x, v = np.zeros((planes, 34), np.uint8), np.zeros(scalars, np.uint8)
    mask = np.zeros(N_ACTIONS, np.uint8)
    lib().mj_encode_view(flat.ctypes.data, safe.ctypes.data, x.ctypes.data, v.ctypes.data,
                         mask.ctypes.data)
    return x, v, mask


class NativeAgent:
    def __init__(self, path: str) -> None:
        torch.set_num_threads(1)  # evaluation runs many agents side by side
        self.net = load_policy(path)
        self.name = f"native:{path}"

    @torch.no_grad()
    def scores(self, state: GameState, seat: int, legal: list[Action]) -> dict[Action, float]:
        x, v, _ = encode_view(state, seat)
        mask = np.zeros((1, N_ACTIONS), np.uint8)
        mask[0, [encode_action(a) for a in legal]] = 1
        out = self.net(torch.from_numpy(x)[None], torch.from_numpy(v)[None],
                       torch.from_numpy(mask))
        logp = torch.log_softmax(out[0], -1)
        return {a: float(logp[encode_action(a)]) for a in legal}

    def act(self, state: GameState, seat: int, legal: list[Action]) -> Action:
        if len(legal) == 1:
            return legal[0]
        sc = self.scores(state, seat, legal)
        return max(sc, key=lambda a: (sc[a], -encode_action(a)))


__all__ = ["NativeAgent", "encode_view"]
