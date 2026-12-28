"""Duplicate evaluation at scale: the candidate and a baseline take the same seat on the same
wall against the same opponents, once per seat. Uncertainty is over walls, the independent unit.

    uv run python -m ai.native.evaluate checkpoints/x.pt --walls 100000
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import torch

from ai.native import Pool
from ai.native.net import load_policy

CEM, RULE, NEVER, NEAR = 100, 101, 102, 103
# three other seats, in turn order after the candidate
OPPONENTS = {"cem": (CEM, CEM, CEM), "rule": (RULE, RULE, RULE), "mixed": (RULE, NEVER, NEAR)}
Act = Callable[[torch.Tensor, torch.Tensor, torch.Tensor], torch.Tensor]


@torch.no_grad()
def play(nets: list[Act], table: list[list[int]], group: int, walls: int, seed: int,
         device: str, threads: int, envs: int = 8192) -> np.ndarray:
    """Greedy play of walls x group deals; controller i is nets[i]. Returns Pool.results()."""
    pool = Pool(min(envs, walls * group), seed, threads, table, group, walls * group, oracle=False)
    pool.step()
    while (pool.who >= 0).any():
        act = np.full(pool.n, 73, np.int32)
        for i, net in enumerate(nets):
            idx = np.flatnonzero(pool.who == i)
            if len(idx):
                x, v, m = (torch.from_numpy(a[idx]).to(device)
                           for a in (pool.x, pool.v, pool.mask))
                with torch.autocast(device.split(":")[0], torch.bfloat16):
                    act[idx] = net(x, v, m).argmax(1).cpu().numpy()
        pool.step(act)
    return pool.results()


def duplicate(net: Act, opponents: tuple[int, ...], walls: int, seed: int, device: str,
              threads: int, baseline: int = CEM, other: Act | None = None) -> np.ndarray:
    """Per wall: score difference, then candidate and baseline (score, win, deal-in) per hand.
    With `other`, that network is controller 1 (use it as baseline or opponent)."""
    table = []
    for seat in range(4):
        for who in (0, baseline):
            row = [0] * 4
            row[seat] = who
            for k, o in enumerate(opponents):
                row[(seat + 1 + k) % 4] = o
            table.append(row)
    nets = [net] if other is None else [net, other]
    r = play(nets, table, 8, walls, seed, device, threads).reshape(walls, 4, 2, 7)
    seats = np.arange(4)
    pay = np.stack([r[:, s, :, s] for s in seats], 1).astype(float)  # walls, seat, side
    win = np.stack([r[:, s, :, 4] == s for s in seats], 1)
    lose = np.stack([r[:, s, :, 5] == s for s in seats], 1)
    out = [(pay[..., 0] - pay[..., 1]).mean(1)]
    for side in (0, 1):
        out += [a[..., side].mean(1) for a in (pay, win, lose)]
    return np.stack(out, 1)


def summarise(d: np.ndarray) -> dict[str, float]:
    m = d.mean(0)
    return {"diff": m[0], "se": d[:, 0].std(ddof=1) / math.sqrt(len(d)), "score": m[1],
            "win": m[2], "deal_in": m[3], "base_score": m[4], "base_win": m[5],
            "base_deal_in": m[6], "hands": float(len(d) * 4)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("checkpoint")
    ap.add_argument("--walls", type=int, default=100_000)
    ap.add_argument("--seed", type=int, default=900_000_000)
    ap.add_argument("--device", default="cuda:0" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--threads", type=int, default=32)
    ap.add_argument("--opponents", nargs="+", default=list(OPPONENTS))
    ap.add_argument("--versus", help="another checkpoint: baseline in its own self-play field")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    net, rows = load_policy(a.checkpoint, a.device), {}
    fields = {k: (OPPONENTS[k], CEM, None) for k in a.opponents}
    if a.versus:
        fields = {"versus": ((1, 1, 1), 1, load_policy(a.versus, a.device))}
    for name, (opp, base, other) in fields.items():
        s = summarise(duplicate(net, opp, a.walls, a.seed, a.device, a.threads, base, other))
        rows[name] = s
        print(f"{name:7s} {s['diff']:+7.2f} ± {s['se']:.2f} points/hand "
              f"(t {s['diff'] / s['se']:+.1f}, {s['hands']:.0f} hands) | "
              f"win {s['win']:.1%} vs {s['base_win']:.1%} | deal-in "
              f"{s['deal_in']:.1%} vs {s['base_deal_in']:.1%} | {s['score']:+.1f} vs "
              f"{s['base_score']:+.1f}", flush=True)
    if a.out:
        a.out.write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
