"""The native engine must agree with engine/ on every legal move, score and payment."""

from __future__ import annotations

import random
import shutil

import numpy as np
import pytest

from ai.agents import RuleAgent
from engine.actions import decode_action, encode_action
from engine.game import Phase, acting_players, apply_action, get_legal_actions, new_game
from engine.wall import shuffled_wall

pytestmark = pytest.mark.skipif(shutil.which("g++") is None, reason="needs g++")


def _replay(seed: int, random_share: float, check_scores: bool = True) -> str:
    from ai.native import RULE_PARAMS, Hand

    rng = random.Random(seed)
    ctx = {"dealer": seed % 4, "round_wind": seed // 4 % 4, "dealer_streak": seed % 3}
    s = new_game(seed, **ctx)
    h = Hand(shuffled_wall(random.Random(seed)), ctx["dealer"], ctx["round_wind"],
             ctx["dealer_streak"])
    agents = [RuleAgent(0.0, i, params=p) for i, p in enumerate(RULE_PARAMS)]
    while s.phase is not Phase.ENDED:
        p = acting_players(s)[0]
        assert h.actor() == p
        legal = get_legal_actions(s, p)
        ids = [encode_action(a) for a in legal]
        assert sorted(ids) == list(np.flatnonzero(h.legal(p))), (seed, s.phase)
        k = rng.randrange(len(agents))
        if check_scores:
            theirs = agents[k].scores(s, p, legal)
            mine = h.rule_scores(p, k)
            for a, v in theirs.items():
                assert mine[encode_action(a)] == pytest.approx(v, abs=1e-9), (seed, a)
        # winning whenever possible would hide the rules about passing on a win
        a = rng.choice(ids) if rng.random() < random_share else \
            encode_action(agents[k].act(s, p, legal))
        s, _ = apply_action(s, p, decode_action(a))
        h.apply(p, a)
    r = s.result
    assert r is not None and h.actor() == -1
    out = h.result()
    assert out[:4] == r["payments"], (seed, r)
    if r["kind"] == "HU":
        assert out[4] == r["winner"] and out[6] == sum(i["tai"] for i in r["tai_breakdown"])
    return str(r["kind"])


@pytest.mark.parametrize("random_share", [0.0, 0.1, 1.0])
def test_matches_python_engine(random_share: float) -> None:
    kinds = {_replay(seed, random_share) for seed in range(60)}
    assert "HU" in kinds


def test_policy_features_ignore_hidden_tiles() -> None:
    """Swapping tiles the seat cannot see must not change what its policy sees."""
    from ai.native import Hand

    wall = shuffled_wall(random.Random(5))
    # seat 1 and seat 2 trade two tiles, and the undealt wall is reordered
    other = list(wall)
    i, j = next((i, j) for i in range(4, 8) for j in range(8, 12)
                if wall[i] != wall[j] and max(wall[i], wall[j]) < 34)
    other[i], other[j] = other[j], other[i]
    mid = [t for t in range(70, 100) if wall[t] < 34]
    other[mid[0]], other[mid[1]] = other[mid[1]], other[mid[0]]
    a, b = Hand(wall), Hand(other)
    for u, v in zip(a.encode(0), b.encode(0), strict=True):
        assert np.array_equal(u, v)
