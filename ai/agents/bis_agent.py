"""Belief-informed search (BIS): PIMC over the current Lv5 with a choice of world sampler.

    uniform  opponents' concealed tiles redealt at random from the unseen pool (old PIMC)
    oracle   opponents keep their real hands, only the wall is reshuffled. Cheating: it is
             the upper bound of what better hidden-information inference can buy
    belief   opponents' hands drawn from a learned belief model (ai.belief)

Every candidate meets the same worlds (common random numbers); the agent leaves Lv5's
choice only when another candidate beats it on those worlds by a paired t of `z` or more.
See docs/RESEARCH_BELIEF_SEARCH.md.

    bis:world=oracle,samples=16,k=3,z=1.5
"""

from __future__ import annotations

import random
from typing import Any

from ai.agents import LEVEL5_PARAMS
from ai.agents.rule_agent import RuleAgent
from ai.agents.search_agent import _hidden_kongs, _paired_t, determinize
from engine.actions import Action, ActionType
from engine.game import GameState, Phase, acting_players, apply_action, get_legal_actions


def reshuffle_wall(state: GameState, rng: random.Random) -> GameState:
    s = state.clone()
    wall = list(s.wall)
    rng.shuffle(wall)
    s.wall = wall
    return s


class BisAgent:
    name = "bis"

    def __init__(self, world: str = "oracle", samples: int = 16, k: int = 3, z: float = 1.5,
                 seed: int | None = None, belief: Any = None, when: str = "all") -> None:
        if world not in ("uniform", "oracle", "belief"):
            raise ValueError(f"unknown world sampler {world!r}")
        self.world = world
        self.samples = samples
        self.k = k
        self.z = z
        self.belief = belief
        # "calm": search only while nobody has declared and the wall is not late, so the
        # search plays offence and Lv5 keeps every defensive decision
        self.when = when
        self.rng = random.Random(seed)
        self.rule = RuleAgent(0.0, seed, params=LEVEL5_PARAMS)
        self._rollout = [RuleAgent(0.0, (seed or 0) * 7 + i, params=LEVEL5_PARAMS)
                         for i in range(4)]
        self.stats = {"searched": 0, "overrides": 0}

    def _sample(self, state: GameState, seat: int, weights: Any = None) -> GameState:
        if self.world == "oracle":
            return reshuffle_wall(state, self.rng)
        if self.world == "belief":
            from ai.belief import sample_world

            return sample_world(state, seat, self.rng, self.belief, weights=weights)
        return determinize(state, seat, self.rng, ready=True)

    def _value(self, s: GameState, seat: int) -> float:
        while s.phase is not Phase.ENDED:
            p = acting_players(s)[0]
            s, _ = apply_action(s, p, self._rollout[p].act(s, p, get_legal_actions(s, p)))
        assert s.result is not None
        return float(s.result["payments"][seat])

    def act(self, state: GameState, seat: int, legal: list[Action]) -> Action:
        own_discard = state.phase is Phase.DISCARD and state.turn == seat
        calm = (not any(state.declared_ting[p] for p in range(4) if p != seat)
                and state.drawable() >= self.rule.params.late_wall)
        if (len(legal) == 1 or not own_discard or any(a.type is ActionType.HU for a in legal)
                or (self.world != "oracle" and _hidden_kongs(state, seat))
                or (self.when == "calm" and not calm)):
            return self.rule.act(state, seat, legal)
        scored = self.rule.scores(state, seat, legal)
        cands = sorted(legal, key=lambda a: -scored[a])[: self.k]
        if len(cands) == 1:
            return cands[0]
        self.stats["searched"] += 1
        values: list[list[float]] = [[] for _ in cands]
        weights = None
        if self.world == "belief":
            from ai.belief import kind_weights

            weights = kind_weights(self.belief, state, seat)
        for _ in range(self.samples):
            world = self._sample(state, seat, weights)
            for i, a in enumerate(cands):
                after, _ = apply_action(world, seat, a)
                values[i].append(self._value(after, seat))
        best, best_t = 0, self.z
        for i in range(1, len(cands)):
            t = _paired_t([a - b for a, b in zip(values[i], values[0], strict=True)])
            if t >= best_t:
                best, best_t = i, t
        if best:
            self.stats["overrides"] += 1
        return cands[best]


def bis_agent(arg: str, seed: int) -> BisAgent:
    opts: dict[str, Any] = {}
    for kv in filter(None, arg.split(",")):
        k, _, v = kv.partition("=")
        if k in ("world", "model", "when"):
            opts[k] = v
        else:
            opts[k] = int(v) if k in ("samples", "k") else float(v)
    if opts.get("world") == "belief":
        from ai.belief import load_belief

        opts["belief"] = load_belief(str(opts.pop("model", "checkpoints/belief_v2.pt")))
    return BisAgent(seed=seed, **opts)
