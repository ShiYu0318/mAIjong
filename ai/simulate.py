"""Batch self-play simulation with per-seat statistics.

Agent specs: "random", "rule" (T=0), "rule:1.5", "lv1".."lv5", and any extra specs
registered with `register_agent` (e.g. neural agents loading checkpoints).

Records are stored compactly as {"seed", "agents", "ruleset", "actions": [[player, id], …]}:
the engine is deterministic, so every intermediate state can be replayed exactly.
"""

from __future__ import annotations

import contextlib
import gzip
import json
import multiprocessing
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai.agents import Agent, RandomAgent, RuleAgent, create_agent
from engine.actions import decode_action, encode_action
from engine.game import GameState, Phase, acting_players, apply_action, get_legal_actions, new_game

AgentFactory = Callable[[str, int], Agent]
_REGISTRY: dict[str, AgentFactory] = {}


def register_agent(prefix: str, factory: AgentFactory) -> None:
    _REGISTRY[prefix] = factory


def tuned_params(path: str | None) -> Any:
    """RuleParams saved by ai.training.tune (checkpoints/rule_tuned.json by default)."""
    import json
    from pathlib import Path

    from ai.agents.rule_agent import RuleParams

    data = json.loads(Path(path or "checkpoints/rule_tuned.json").read_text())
    return RuleParams(**data["params"])


def make_agent(spec: str, seed: int) -> Agent:
    name, _, arg = spec.partition(":")
    if name == "random":
        return RandomAgent(seed)
    if name == "rule":
        return RuleAgent(float(arg) if arg else 0.0, seed)
    if name == "rulex":  # rulex:declare=6,calls=ready — rule agent variants (see RuleAgent)
        opts: dict[str, str | int | float] = {}
        for kv in filter(None, arg.split(",")):
            k, _, v = kv.partition("=")
            if v in ("True", "False"):
                opts[k] = v == "True"
                continue
            try:
                opts[k] = int(v)
            except ValueError:
                try:
                    opts[k] = float(v)
                except ValueError:
                    opts[k] = v
        return RuleAgent(0.0, seed, **opts)  # type: ignore[arg-type]
    if name == "tuned":  # tuned[:path], rule agent with parameters from ai.training.tune
        return RuleAgent(0.0, seed, params=tuned_params(arg or None))
    if name == "eff":  # eff[:samples[,tuned]] — rule agent with own-draw look-ahead
        from ai.agents.efficiency_agent import EfficiencyAgent

        parts = arg.split(",") if arg else []
        samples = int(parts[0]) if parts and parts[0] else 48
        params = tuned_params(None) if "tuned" in parts[1:] else None
        return EfficiencyAgent(0.0, seed, samples=samples, params=params)
    if name == "search":  # search[:samples[,tuned]], PIMC over the (tuned) rule agent
        from ai.agents.search_agent import SearchAgent

        parts = arg.split(",") if arg else []
        samples = int(parts[0]) if parts and parts[0] else 32
        params = tuned_params(None) if "tuned" in parts[1:] else None
        if "lv5" in parts[1:]:
            from ai.agents import LEVEL5_PARAMS

            params = LEVEL5_PARAMS
        return SearchAgent(samples=samples, seed=seed, params=params,
                           defense="defense" in parts[1:])
    if name == "bis":  # bis:world=oracle|uniform|belief,samples=16,k=3,z=1.5
        from ai.agents.bis_agent import bis_agent

        return bis_agent(arg, seed)
    if name == "vote" and arg:  # vote:lv5+rule+bc_v3, majority of several agents
        from ai.agents.vote_agent import vote_agent

        return vote_agent(arg, seed)
    if name == "rollq" and arg:  # rollq:checkpoint[,margin], Lv5 with a learned discard
        from ai.rollout_q import RolloutQAgent

        path, _, margin = arg.partition(",")
        return RolloutQAgent(path, float(margin) if margin else 3.0, seed)
    if name.startswith("lv") and name[2:].isdigit():
        return create_agent(int(name[2:]), seed)
    if name in _REGISTRY:
        return _REGISTRY[name](arg, seed)
    if name in ("ppo", "dqn", "bc") and arg:  # neural checkpoints (needs the ai extra)
        from ai.agents.neural_agent import agent_from_checkpoint

        return agent_from_checkpoint(arg, 0.1, seed)
    if name == "native" and arg:  # native:checkpoint, trained by ai.native.train (needs g++)
        from ai.native.agent import NativeAgent

        return NativeAgent(arg)
    if name == "sb3" and arg:  # Stable-Baselines3 MaskablePPO zip
        from ai.agents.sb3_agent import Sb3Agent

        return Sb3Agent(arg, 0.1, seed)
    raise ValueError(f"unknown agent spec {spec!r}")


def play_hand(agents: list[Agent], seed: int) -> tuple[GameState, list[list[int]]]:
    s = new_game(seed=seed)
    actions: list[list[int]] = []
    while s.phase is not Phase.ENDED:
        p = acting_players(s)[0]
        a = agents[p].act(s, p, get_legal_actions(s, p))
        actions.append([p, encode_action(a)])
        s, _ = apply_action(s, p, a)
    return s, actions


def replay_states(seed: int, actions: list[list[int]], ruleset: int = 1
                  ) -> Iterator[tuple[GameState, int, int]]:
    """Yield (state before action, player, action_id) for a recorded hand. Pass the record's
    "ruleset"; records from before that field were played under version 1."""
    s = new_game(seed=seed, ruleset=ruleset)
    for p, aid in actions:
        yield s, p, aid
        s, _ = apply_action(s, p, decode_action(aid))


@dataclass
class SeatStats:
    hands: int = 0
    wins: int = 0
    self_draws: int = 0
    deal_ins: int = 0
    tai_on_win: int = 0
    score: int = 0

    def add(self, other: SeatStats) -> None:
        for k in self.__dataclass_fields__:
            setattr(self, k, getattr(self, k) + getattr(other, k))

    def summary(self) -> dict[str, float]:
        n = max(1, self.hands)
        return {
            "hands": self.hands,
            "win_rate": self.wins / n,
            "self_draw_rate": self.self_draws / n,
            "deal_in_rate": self.deal_ins / n,
            "avg_tai_on_win": self.tai_on_win / max(1, self.wins),
            "avg_score": self.score / n,
        }


@dataclass
class BatchResult:
    agents: list[str]
    seats: list[SeatStats] = field(default_factory=lambda: [SeatStats() for _ in range(4)])
    draws: int = 0
    hands: int = 0

    def merge(self, other: BatchResult) -> None:
        for a, b in zip(self.seats, other.seats, strict=True):
            a.add(b)
        self.draws += other.draws
        self.hands += other.hands

    def summary(self) -> dict[str, Any]:
        return {
            "hands": self.hands,
            "draw_rate": self.draws / max(1, self.hands),
            "seats": [{"agent": a, **s.summary()} for a, s in
                      zip(self.agents, self.seats, strict=True)],
        }


def _record(res: BatchResult, s: GameState) -> None:
    res.hands += 1
    r = s.result
    assert r is not None
    for p in range(4):
        st = res.seats[p]
        st.hands += 1
        st.score += r["payments"][p]
    if r["kind"] == "DRAW":
        res.draws += 1
        return
    w = r["winner"]
    res.seats[w].wins += 1
    res.seats[w].tai_on_win += sum(i["tai"] for i in r["tai_breakdown"])
    if r["self_draw"]:
        res.seats[w].self_draws += 1
    elif r.get("loser") is not None:
        res.seats[r["loser"]].deal_ins += 1


def _run_chunk(args: tuple[list[str], list[int], bool, int]) -> tuple[BatchResult, list[str]]:
    specs, seeds, keep, rotate = args
    res = BatchResult(list(specs))
    lines: list[str] = []
    for seed in seeds:
        # rotate seats so no agent always sits as the first dealer
        shift = seed % 4 if rotate else 0
        order = [specs[(p - shift) % 4] for p in range(4)]
        agents = [make_agent(spec, seed * 4 + i) for i, spec in enumerate(order)]
        s, actions = play_hand(agents, seed)
        rotated = BatchResult(order)
        _record(rotated, s)
        for p in range(4):
            res.seats[(p - shift) % 4].add(rotated.seats[p])
        res.draws += rotated.draws
        res.hands += 1
        if keep:
            lines.append(json.dumps({"seed": seed, "agents": order, "actions": actions,
                                     "ruleset": s.ruleset, "result": s.result}, ensure_ascii=False))
    return res, lines


def run_batch(
    specs: list[str],
    n_hands: int,
    seed: int = 0,
    workers: int = 1,
    save_path: Path | None = None,
    rotate: bool = True,
    progress: Callable[[int], None] | None = None,
) -> BatchResult:
    if len(specs) != 4:
        raise ValueError("need four agent specs")
    seeds = list(range(seed, seed + n_hands))
    chunk = max(1, min(200, n_hands // max(1, workers * 4)))
    jobs = [(specs, seeds[i:i + chunk], save_path is not None, int(rotate))
            for i in range(0, n_hands, chunk)]
    total = BatchResult(list(specs))
    done = 0
    with contextlib.ExitStack() as stack:
        out = stack.enter_context(gzip.open(save_path, "wt", encoding="utf-8")) \
            if save_path else None
        if workers <= 1:
            results: Iterator[tuple[BatchResult, list[str]]] = map(_run_chunk, jobs)
        else:
            # spawn, not fork: the web server runs this from a thread, and a forked child of
            # a threaded process can inherit a held lock and never exit (seen on Linux)
            pool = stack.enter_context(ProcessPoolExecutor(
                workers, mp_context=multiprocessing.get_context("spawn")))
            results = pool.map(_run_chunk, jobs)
        for res, lines in results:
            total.merge(res)
            if out is not None:
                for line in lines:
                    out.write(line + "\n")
            done += res.hands
            if progress:
                progress(done)
    return total


def read_records(path: Path) -> Iterator[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)
