"""Native (C++) self-play engine: a port of `engine/` that runs thousands of hands at once.

The library is compiled on first use with g++ into ai/native/build/ and is only needed for
training and for agents trained on its features. `engine/` remains the reference; the port is
checked against it move by move in tests/ai/test_native.py.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import subprocess
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from ai.agents import LEVEL5_PARAMS
from ai.agents.rule_agent import RuleParams

HERE = Path(__file__).resolve().parent
N_ACTIONS = 108
# controllers 100, 101, ... of a Pool: the opponents used in the project's evaluations
RULE_NAMES = ("cem", "rule", "never", "near")
RULE_PARAMS = (LEVEL5_PARAMS, RuleParams(), RuleParams(declare="never"), RuleParams(calls="near"))


def _build() -> Path:
    src = HERE / "engine.cpp"
    tag = hashlib.sha256(src.read_bytes()).hexdigest()[:12]
    out = HERE / "build" / f"engine-{tag}.so"
    if not out.exists():
        out.parent.mkdir(exist_ok=True)
        tmp = out.with_suffix(f".{os.getpid()}.tmp")
        subprocess.run(["g++", "-O3", "-march=native", "-ffp-contract=off", "-std=c++17",
                        "-fopenmp", "-shared", "-fPIC", str(src), "-o", str(tmp)], check=True)
        tmp.replace(out)
    return out


def _rule_row(p: RuleParams) -> list[float]:
    decl = {"always": 0, "never": 10_000}.get(str(p.declare), p.declare)
    return [p.w_shanten, p.w_live, p.honor_discard, p.ting_bonus, p.value_pon, p.fold_ready,
            p.fold_one, p.fold_far, p.late_wall, p.fold_late_near, p.fold_late_far, p.threat_turn,
            p.threat_scale, float(decl), float(p.calls == "near")]


@lru_cache(maxsize=1)
def lib() -> Any:
    so = ctypes.CDLL(str(_build()))
    P, N, L = ctypes.c_void_p, ctypes.c_int, ctypes.c_int64
    so.mj_init.argtypes = [P, ctypes.c_long, P, ctypes.c_long, P, N]
    so.mj_pool.argtypes, so.mj_pool.restype = [N, ctypes.c_uint64, N, P, N, N, L, N], P
    so.mj_step.argtypes = [P] * 12
    so.mj_gae.argtypes = [N, N, P, P, P, P, P, ctypes.c_float, P, P, P, N]
    so.mj_rule_actions.argtypes = [P, N, P]
    so.mj_free.argtypes = so.mj_del.argtypes = so.mj_actor.argtypes = [P]
    so.mj_new.argtypes, so.mj_new.restype = [P, N, N, N], P
    so.mj_legal.argtypes = [P, N, P]
    so.mj_apply.argtypes = [P, N, N]
    so.mj_pay.argtypes = so.mj_results.argtypes = [P, P]
    so.mj_dims.argtypes = [P]
    so.mj_scores.argtypes = [P, N, N, P]
    so.mj_encode.argtypes = [P, N, P, P, P]
    so.mj_encode_view.argtypes = [P] * 5
    data = HERE.parent.parent / "engine" / "data"
    suit, honor = (np.frombuffer(zlib.decompress((data / f"shanten_{k}.bin.z").read_bytes()),
                                 np.uint8) for k in ("suit", "honor"))
    rules = np.array([_rule_row(p) for p in RULE_PARAMS])
    so.mj_init(suit.ctypes.data, len(suit), honor.ctypes.data, len(honor), rules.ctypes.data,
               len(rules))
    return so


def dims() -> tuple[int, int, int, int]:
    """(tile planes, scalars, critic-only planes, critic-only scalars)"""
    d = np.zeros(5, np.int32)
    lib().mj_dims(d.ctypes.data)
    return int(d[0]), int(d[1]), int(d[2]), int(d[3])


class Hand:
    """One hand on the native engine."""

    def __init__(self, wall: list[int], dealer: int = 0, round_wind: int = 0,
                 streak: int = 0) -> None:
        w = np.array(wall, np.uint8)
        self.h = lib().mj_new(w.ctypes.data, dealer, round_wind, streak)

    def __del__(self) -> None:
        lib().mj_del(self.h)

    def actor(self) -> int:
        return int(lib().mj_actor(self.h))

    def legal(self, p: int) -> np.ndarray:
        m = np.zeros(N_ACTIONS, np.uint8)
        lib().mj_legal(self.h, p, m.ctypes.data)
        return m

    def apply(self, p: int, a: int) -> None:
        lib().mj_apply(self.h, p, a)

    def result(self) -> list[int]:
        """payments ×4, winner, loser, tai"""
        o = np.zeros(7, np.int32)
        lib().mj_pay(self.h, o.ctypes.data)
        return [int(v) for v in o]

    def rule_scores(self, p: int, rule: int = 0) -> np.ndarray:
        o = np.zeros(N_ACTIONS)
        lib().mj_scores(self.h, p, rule, o.ctypes.data)
        return o

    def encode(self, p: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        n_planes, n_scalars, _, _ = dims()
        x, v = np.zeros((n_planes, 34), np.uint8), np.zeros(n_scalars, np.uint8)
        m = np.zeros(N_ACTIONS, np.uint8)
        lib().mj_encode(self.h, p, x.ctypes.data, v.ctypes.data, m.ctypes.data)
        return x, v, m


class Pool:
    """Many hands in lockstep; every step returns one decision per environment.

    `table` rows say who sits in seats 0-3: 0-99 are external policies, 100+i RULE_PARAMS[i].
    Deal d uses row d % len(table) and wall number d // group.
    """

    def __init__(self, n: int, seed: int, threads: int, table: list[list[int]], group: int = 1,
                 total: int = -1, vary: bool = False, oracle: bool = True) -> None:
        t = np.array(table, np.int32)
        self.n, self.threads, self.total = n, threads, total
        self.h = lib().mj_pool(n, seed, threads, t.ctypes.data, len(t), group, total, int(vary))
        p, s, op, os_ = dims()
        self.x, self.v = np.zeros((n, p, 34), np.uint8), np.zeros((n, s), np.uint8)
        self.ox, self.ov = np.zeros((n, op, 34), np.uint8), np.zeros((n, os_), np.uint8)
        self.mask = np.zeros((n, N_ACTIONS), np.uint8)
        self.seat, self.who = np.zeros(n, np.int32), np.zeros(n, np.int32)
        self.done, self.pay = np.zeros(n, np.uint8), np.zeros((n, 4), np.float32)
        self.info = np.zeros((n, 5), np.int64)
        self.oracle = oracle

    def __del__(self) -> None:
        lib().mj_free(self.h)

    def step(self, actions: np.ndarray | None = None) -> None:
        a = None if actions is None else np.ascontiguousarray(actions, np.int32)
        lib().mj_step(self.h, None if a is None else a.ctypes.data, self.x.ctypes.data,
                      self.v.ctypes.data, self.ox.ctypes.data if self.oracle else None,
                      self.ov.ctypes.data, self.mask.ctypes.data, self.seat.ctypes.data,
                      self.who.ctypes.data, self.done.ctypes.data, self.pay.ctypes.data,
                      self.info.ctypes.data)

    def rule_actions(self, rule: int = 0) -> np.ndarray:
        out = np.zeros(self.n, np.int32)
        lib().mj_rule_actions(self.h, rule, out.ctypes.data)
        return out

    def results(self) -> np.ndarray:
        """(total, 7): payments x4, winner, loser, tai of every deal, once all are played."""
        out = np.zeros((self.total, 7), np.int32)
        lib().mj_results(self.h, out.ctypes.data)
        return out


def gae(seat: np.ndarray, who: np.ndarray, done: np.ndarray, pay: np.ndarray, val: np.ndarray,
        lam: float, threads: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Advantages, returns and validity for (T, N) rollouts where four seats share a column."""
    t, n = seat.shape
    adv, ret = np.zeros((t, n), np.float32), np.zeros((t, n), np.float32)
    ok = np.zeros((t, n), np.uint8)
    lib().mj_gae(t, n, seat.ctypes.data, who.ctypes.data, done.ctypes.data, pay.ctypes.data,
                 val.ctypes.data, lam, adv.ctypes.data, ret.ctypes.data, ok.ctypes.data, threads)
    return adv, ret, ok.astype(bool)
