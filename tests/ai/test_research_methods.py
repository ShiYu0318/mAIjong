"""Belief search, river reader, oracle critic and the extra rule-agent levers."""

from __future__ import annotations

import collections
import random
from pathlib import Path

import numpy as np
import pytest

from engine.game import GameState, Phase, acting_players, apply_action, get_legal_actions, new_game


def _advance(seed: int, steps: int) -> GameState:
    from ai.simulate import make_agent

    agents = [make_agent("lv5", seed * 4 + p) for p in range(4)]
    s = new_game(seed=seed)
    for _ in range(steps):
        if s.phase is Phase.ENDED:
            break
        p = acting_players(s)[0]
        s, _ = apply_action(s, p, agents[p].act(s, p, get_legal_actions(s, p)))
    return s


def _tiles(s: GameState) -> collections.Counter[int]:
    return collections.Counter([t for p in range(4) for t in s.hands[p]] + list(s.wall))


def _play(agent: object, seed: int) -> GameState:
    from ai.simulate import make_agent

    agents = [agent] + [make_agent("lv5", seed * 4 + p) for p in range(1, 4)]
    s = new_game(seed=seed)
    while s.phase is not Phase.ENDED:
        p = acting_players(s)[0]
        s, _ = apply_action(s, p, agents[p].act(s, p, get_legal_actions(s, p)))  # type: ignore[attr-defined]
    return s


@pytest.fixture(scope="module")
def belief_model(tmp_path_factory: pytest.TempPathFactory) -> str:
    from ai.belief import _gen_chunk, train

    d = tmp_path_factory.mktemp("belief")
    data = _gen_chunk(([1, 2, 3, 4], 0.6))
    np.savez_compressed(d / "b.npz", **data)
    out = d / "b.pt"
    best = train(d / "b.npz", out, epochs=1, batch=64, device="cpu")
    assert best["val_nll"] < 10
    return str(out)


def test_belief_labels_and_unseen() -> None:
    from ai.belief import labels, shanten_labels, unseen_counts

    s = _advance(5, 30)
    counts, ready = labels(s, 0)
    assert counts.shape == (3, 34) and ready.shape == (3,)
    for k in range(3):
        assert counts[k].sum() == sum(1 for t in s.hands[(1 + k) % 4] if t < 34)
    assert (unseen_counts(s, 0) >= counts.sum(0)).all()
    sh = shanten_labels(counts[None])
    assert sh.shape == (1, 3) and ((sh >= 0) & (sh <= 4)).all()


def test_belief_sampler_keeps_the_table(belief_model: str) -> None:
    from ai.belief import _structured, kind_weights, load_belief, sample_world

    model = load_belief(belief_model)
    for seed in range(6):
        s = _advance(seed, 10 + 9 * seed)
        if s.phase is Phase.ENDED:
            continue
        kinds, shan = kind_weights(model, s, 0)
        assert kinds.shape == (3, 34) and np.allclose(shan.sum(-1), 1)
        w = sample_world(s, 0, random.Random(seed), model)
        assert _tiles(w) == _tiles(s)
        assert [len(h) for h in w.hands] == [len(h) for h in s.hands]
        assert w.hands[0] == s.hands[0]
    avail = np.full(34, 4, dtype=np.int64)
    hand = _structured(np.full(34, 1 / 34), avail, 16, 1, random.Random(0))
    assert hand is not None and len(hand) == 16


@pytest.mark.parametrize("world", ["oracle", "uniform", "belief"])
def test_bis_agent_plays_a_hand(world: str, belief_model: str) -> None:
    from ai.agents.bis_agent import BisAgent, bis_agent
    from ai.belief import load_belief

    agent = BisAgent(world=world, samples=2, k=2, seed=1,
                     belief=load_belief(belief_model) if world == "belief" else None)
    s = _play(agent, 7)
    assert s.result is not None and agent.stats["searched"] > 0
    calm = bis_agent(f"world={world},samples=2,k=2,z=1.0,when=calm"
                     + (f",model={belief_model}" if world == "belief" else ""), 3)
    assert calm.when == "calm" and calm.samples == 2
    with pytest.raises(ValueError):
        BisAgent(world="psychic")


def test_oracle_features_see_hidden_hands() -> None:
    from ai.oracle import ORACLE_DIM, oracle_features

    s = _advance(9, 20)
    x = oracle_features(s, 0)
    assert x.shape == (ORACLE_DIM,)
    assert x[:34].sum() * 4 == pytest.approx(sum(1 for t in s.hands[1] if t < 34))
    assert x[102:136].sum() * 4 == pytest.approx(sum(1 for t in s.wall if t < 34))


def test_oracle_critic_ppo_trains(tmp_path: Path) -> None:
    from ai.training.ppo_trainer import PPOConfig, train_ppo

    cfg = PPOConfig(n_envs=2, rollout_steps=16, updates=2, eval_every=2, eval_hands=2,
                    value_warmup=1, oracle_critic=True, device="cpu", mini_batch=16)
    best = train_ppo(cfg, tmp_path / "ppo.pt", run=str(tmp_path / "run"))
    assert "eval_win_rate" in best and (tmp_path / "ppo.pt").exists()


# ------------------------------------------------------------------ river reader
def _mjlog() -> str:
    hai = [
        [0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48],
        [1, 2, 5, 9, 13, 17, 21, 25, 29, 33, 37, 41, 45],
        [3, 6, 10, 14, 18, 22, 26, 30, 34, 38, 42, 46, 49],
        [7, 11, 15, 19, 23, 27, 31, 35, 39, 43, 47, 50, 51],
    ]
    pon = (0 << 9) | (3 << 5) | 0x8 | 3  # pon of 1m (tiles 0,1,2), the claimed one is 0
    init = " ".join(f'hai{p}="{",".join(map(str, h))}"' for p, h in enumerate(hai))
    return (f'<mjloggm ver="2.3"><INIT seed="0,0,0,0,0,52" oya="0" {init}/>'
            f'<T100/><D0/><N who="1" m="{pon}"/><E5/><V60/><REACH who="2" step="1"/><F60/>'
            '<W61/><G61/><AGARI who="0"/></mjloggm>')


def test_mjlog_parser_and_meld_codes() -> None:
    from ai.river import N_FEATURES, _meld, parse_mjlog, unseen

    xs, ys = parse_mjlog(_mjlog(), random.Random(0), 1.0)
    assert xs and all(len(x) == N_FEATURES for x in xs)
    assert all(int(y.sum()) % 3 == 1 for y in ys)
    assert all((y <= unseen(x)).all() for x, y in zip(xs, ys, strict=True))
    table = xs[-1][34 * 8 + 34:34 * 8 + 68]  # copies visible on the table
    # rivers 5m, 60, 61 (the claimed 1m left the river) + the pon's three 1m
    assert table.sum() == 6 and table[0] == 3
    assert _meld((0 << 9) | (3 << 5) | 0x8)[2] == "pon"
    assert _meld(0x4) == ([0, 4, 8], 0, "chi")
    assert _meld(8 << 8)[2] == "ankan"
    assert _meld((8 << 8) | 1)[1:] == (8, "minkan")
    assert _meld((0 << 9) | (2 << 5) | 0x10)[0] == [2]


def test_river_compare_runs(tmp_path: Path) -> None:
    import gzip

    from ai.river import _th_chunk, _tw_chunk, compare

    x, y = _tw_chunk(([900_000, 900_001], 0.5))
    assert len(x) and (y.sum(1) % 3 == 1).all()
    np.savez_compressed(tmp_path / "tw.npz", x=x, y=y)
    log = tmp_path / "a.xml.gz"
    log.write_bytes(gzip.compress(_mjlog().encode()))
    hx, hy = _th_chunk(([str(log)], 1.0, 0))
    np.savez_compressed(tmp_path / "th.npz", x=hx, y=hy)
    compare(tmp_path / "tw.npz", tmp_path / "th.npz", epochs=1, device="cpu", sizes=[100])


# ------------------------------------------------------------------ rule-agent levers
def test_new_rule_levers_default_off_and_round_trip() -> None:
    from ai.agents import LEVEL5_PARAMS
    from ai.agents.rule_agent import RuleParams
    from ai.simulate import make_agent
    from ai.training.cem_tune import from_params, to_params

    assert to_params(from_params(LEVEL5_PARAMS)) == LEVEL5_PARAMS
    p = RuleParams(call_pon_max=1, call_chi_max=0, toitoi=5, toitoi_w=8.0, value_keep=6.0)
    assert to_params(from_params(p)) == p
    agent = make_agent("rulex:toitoi=4,toitoi_w=8,value_keep=6,call_pon_max=1", 0)
    for seed in range(3):
        assert _play(agent, seed).result is not None
