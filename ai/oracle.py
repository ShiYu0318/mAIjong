"""Oracle features for a centralised critic (CTDE / Suphx-style oracle guiding).

Only the value function sees these: the three other concealed hands (relative seat order),
what is left in the wall, and how far each player is from ready. The policy never does, so
the trained actor still plays from its own view; the critic's sharper estimate only lowers
the variance of the advantages it learns from.
"""

from __future__ import annotations

import numpy as np

from engine import tiles
from engine.game import GameState
from engine.shanten import shanten

N = 34
ORACLE_DIM = 3 * N + N + 4


def oracle_features(state: GameState, seat: int) -> np.ndarray:
    x = np.zeros(ORACLE_DIM, dtype=np.float32)
    for k in range(3):
        p = (seat + 1 + k) % 4
        for t in state.hands[p]:
            if t < N:
                x[k * N + t] += 0.25
    for t in state.wall:
        if t < N:
            x[3 * N + t] += 0.25
    for k in range(4):
        p = (seat + k) % 4
        c = tiles.to_counts(state.hands[p])
        if len(state.hands[p]) % 3 == 1:
            x[4 * N + k] = min(6, shanten(c, len(state.melds[p]))) / 6.0
        else:
            x[4 * N + k] = 1.0
    return x
