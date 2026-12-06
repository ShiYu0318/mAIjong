"""Belief model: what the other players are holding, from what one seat can see.

Self-play knows every hand, so each discard decision gives an exact label: for each
opponent, how many of each tile they hold and whether they are ready. The network sees
only the public view (ai.danger_model.features: rivers, recent discards, tiles let pass
after declaring, melds, counts, what is visible, the wall left) and learns, per opponent, a
distribution over tile kinds; a hand is drawn from it tile by tile, limited by the unseen
copies. Unlike rollout labels these labels carry no luck at all.

    uv run python -m ai.belief generate --hands 20000 --out data/belief/v1.npz
    uv run python -m ai.belief train --data data/belief/v1.npz --out checkpoints/belief_v1.pt

See docs/RESEARCH_BELIEF_SEARCH.md (S1).
"""

from __future__ import annotations

import argparse
import os
import random
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from ai.danger import safe_against
from ai.danger_model import N_FEATURES, _scale, features
from engine import tiles
from engine.game import GameState, Phase, acting_players, apply_action, get_legal_actions, new_game
from engine.ting import waiting_tiles

N_TILES = 34
N_SHANTEN = 5  # classes 0, 1, 2, 3 and 4-or-more
POOL = ("lv5", "rule", "rulex:declare=never", "rulex:calls=near", "rulex:flush=13", "lv4")


def unseen_counts(state: GameState, seat: int) -> np.ndarray:
    """Copies of each tile kind `seat` cannot see (other hands + wall)."""
    seen = np.zeros(N_TILES, dtype=np.int64)
    for t in state.hands[seat]:
        seen[t] += 1
    for p in range(4):
        for t in state.discards[p]:
            if t < N_TILES:
                seen[t] += 1
        for m in state.melds[p]:
            for t in m.tiles:
                if t is not None and t < N_TILES:
                    seen[t] += 1
    return np.maximum(0, 4 - seen)


def labels(state: GameState, seat: int) -> tuple[np.ndarray, np.ndarray]:
    """(3, 34) concealed counts and (3,) ready flags, opponents in seat order after `seat`."""
    counts = np.zeros((3, N_TILES), dtype=np.uint8)
    ready = np.zeros(3, dtype=np.uint8)
    for k in range(3):
        p = (seat + 1 + k) % 4
        for t in state.hands[p]:
            if t < N_TILES:
                counts[k, t] += 1
        hand = state.hands[p]
        if len(hand) % 3 == 1:
            ready[k] = bool(waiting_tiles(tiles.to_counts(hand), len(state.melds[p])))
    return counts, ready


def _gen_chunk(args: tuple[list[int], float]) -> dict[str, np.ndarray]:
    from ai.simulate import make_agent

    seeds, rate = args
    xs, cs, rs, avs = [], [], [], []
    for seed in seeds:
        rng = random.Random(seed)
        agents = [make_agent(POOL[(seed + p) % len(POOL)], seed * 4 + p) for p in range(4)]
        s = new_game(seed=seed)
        while s.phase is not Phase.ENDED:
            p = acting_players(s)[0]
            if s.phase is Phase.DISCARD and s.turn == p and rng.random() < rate:
                c, r = labels(s, p)
                xs.append(features(s, p).astype(np.uint8))
                cs.append(c)
                rs.append(r)
                avs.append(unseen_counts(s, p).astype(np.uint8))
            s, _ = apply_action(s, p, agents[p].act(s, p, get_legal_actions(s, p)))
    return {"x": np.stack(xs), "counts": np.stack(cs), "ready": np.stack(rs),
            "avail": np.stack(avs)}


def generate(hands: int, out: Path, workers: int, rate: float = 0.35,
             start: int = 800_000) -> None:
    seeds = list(range(start, start + hands))
    per = max(1, min(200, hands // (workers * 4) or 1))
    jobs = [(seeds[i:i + per], rate) for i in range(0, len(seeds), per)]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(_gen_chunk, jobs))
    data = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, **data)
    print(f"{len(data['x'])} positions from {hands} hands in {time.time() - t0:.0f}s → {out}")


# ------------------------------------------------------------------ model
def build_model(hidden: int = 512) -> Any:
    import torch

    class BeliefNet(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.body = torch.nn.Sequential(
                torch.nn.Linear(N_FEATURES, hidden), torch.nn.ReLU(),
                torch.nn.Linear(hidden, hidden), torch.nn.ReLU(),
                torch.nn.Linear(hidden, hidden), torch.nn.ReLU())
            self.kind = torch.nn.Linear(hidden, 3 * N_TILES)  # tile-kind logits per opponent
            self.ready = torch.nn.Linear(hidden, 3)
            self.shanten = torch.nn.Linear(hidden, 3 * N_SHANTEN)  # 0, 1, 2, 3, 4+

        def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
            h = self.body(x)
            return (self.kind(h).view(-1, 3, N_TILES), self.ready(h),
                    self.shanten(h).view(-1, 3, N_SHANTEN))

    return BeliefNet()


def _losses(model: Any, x: Any, counts: Any, ready: Any, avail: Any, shan: Any
            ) -> tuple[Any, Any, Any, Any]:
    """Multinomial NLL per held tile (normalised over unseen kinds), ready BCE, and the
    NLL of the uniform-over-unseen-copies baseline for comparison."""
    import torch

    logits, rlog, slog = model(x)
    mask = (avail > 0).unsqueeze(1).expand_as(logits)
    logp = torch.log_softmax(logits.masked_fill(~mask, -1e9), dim=-1)
    n = counts.sum(dim=-1).clamp(min=1)
    nll = -(counts * logp).sum(dim=-1) / n
    base_p = (avail / avail.sum(dim=-1, keepdim=True).clamp(min=1)).unsqueeze(1).expand_as(logits)
    base = -(counts * torch.log(base_p.clamp(min=1e-9))).sum(dim=-1) / n
    bce = torch.nn.functional.binary_cross_entropy_with_logits(rlog, ready)
    ce = torch.nn.functional.cross_entropy(slog.reshape(-1, N_SHANTEN), shan.reshape(-1))
    return nll.mean(), bce, base.mean(), ce


def train(data: Path, out: Path, epochs: int = 10, batch: int = 1024, lr: float = 1e-3,
          device: str = "auto", seed: int = 0) -> dict[str, float]:
    import torch

    from ai.training.device import pick_device

    torch.manual_seed(seed)
    dev = pick_device(device)
    d = np.load(data)
    x = torch.from_numpy(d["x"].astype(np.float32) * _scale())
    counts = torch.from_numpy(d["counts"].astype(np.float32))
    ready = torch.from_numpy(d["ready"].astype(np.float32))
    avail = torch.from_numpy(d["avail"].astype(np.float32))
    shan = torch.from_numpy(shanten_labels(d["counts"]))
    n = len(x)
    idx = torch.randperm(n)
    n_val = max(1000, n // 20)
    val, tr = idx[:n_val], idx[n_val:]
    model = build_model().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    best: dict[str, float] = {"val_nll": float("inf")}

    def batch_of(ix: Any) -> tuple[Any, ...]:
        return (x[ix].to(dev), counts[ix].to(dev), ready[ix].to(dev), avail[ix].to(dev),
                shan[ix].to(dev))

    for epoch in range(1, epochs + 1):
        model.train()
        perm = tr[torch.randperm(len(tr))]
        for i in range(0, len(perm), batch):
            nll, bce, _, ce = _losses(model, *batch_of(perm[i:i + batch]))
            loss = nll + bce + ce
            opt.zero_grad()
            loss.backward()
            opt.step()
        sched.step()
        model.eval()
        with torch.no_grad():
            tot = np.zeros(4)
            for i in range(0, n_val, 8192):
                ix = val[i:i + 8192]
                nll, bce, base, ce = _losses(model, *batch_of(ix))
                tot += np.array([float(nll), float(bce), float(base), float(ce)]) * len(ix)
            vn, vb, vbase, vce = tot / n_val
        print(f"epoch {epoch}: per-tile NLL {vn:.4f} (uniform {vbase:.4f}), ready BCE {vb:.4f}, "
              f"shanten CE {vce:.4f}", flush=True)
        if vn < best["val_nll"]:
            best = {"val_nll": vn, "uniform_nll": vbase, "ready_bce": vb, "shanten_ce": vce,
                    "epoch": epoch}
            out.parent.mkdir(parents=True, exist_ok=True)
            state = {k: v.detach().cpu() for k, v in model.state_dict().items()}
            torch.save({"state_dict": state, **best}, out)
    return best


# ------------------------------------------------------------------ sampling
@lru_cache(maxsize=4)
def load_belief(path: str) -> Any:
    import torch

    torch.set_num_threads(1)
    model = build_model()
    ck = torch.load(path, map_location="cpu", weights_only=False)
    model.load_state_dict(ck["state_dict"])
    model.eval()
    return model


_SCALE = _scale()


def kind_weights(model: Any, state: GameState, seat: int) -> tuple[np.ndarray, np.ndarray]:
    """(3, 34) probabilities of each tile kind in each opponent's hand, and (3, 5)
    probabilities of each opponent's shanten (0, 1, 2, 3, 4+)."""
    import torch

    with torch.no_grad():
        logits, _, slog = model(torch.from_numpy(features(state, seat) * _SCALE)[None])
    kinds: np.ndarray = torch.softmax(logits[0], dim=-1).numpy().astype(np.float64)
    shan: np.ndarray = torch.softmax(slog[0], dim=-1).numpy().astype(np.float64)
    return kinds, shan


def _draw(weights: np.ndarray, avail: np.ndarray, n: int, rng: random.Random) -> list[int] | None:
    """n tiles without replacement, each kind weighted by belief × copies left."""
    av = avail.copy()
    hand: list[int] = []
    for _ in range(n):
        w = weights * av
        total = float(w.sum())
        if total <= 0:
            w = av.astype(np.float64)
            total = float(w.sum())
            if total <= 0:
                return None
        r = rng.random() * total
        t = int(np.searchsorted(np.cumsum(w), r, side="right"))
        t = min(t, N_TILES - 1)
        while av[t] == 0:
            t = (t + 1) % N_TILES
        av[t] -= 1
        hand.append(t)
    return hand


def shanten_labels(counts: np.ndarray) -> np.ndarray:
    """(N, 3) shanten class (0..3, 4 = four or more) of each opponent's true hand."""
    from engine.shanten import shanten

    out = np.zeros(counts.shape[:2], dtype=np.int64)
    for i in range(counts.shape[0]):
        for k in range(3):
            c = [int(v) for v in counts[i, k]]
            size = sum(c)
            if size % 3 != 1:
                out[i, k] = N_SHANTEN - 1
                continue
            out[i, k] = min(N_SHANTEN - 1, max(0, shanten(c, (16 - size) // 3)))
    return out


def _pick(w: np.ndarray, rng: random.Random) -> int:
    total = float(w.sum())
    if total <= 0:
        return -1
    t = int(np.searchsorted(np.cumsum(w), rng.random() * total, side="right"))
    return min(t, len(w) - 1)


_CHOWS = [(s * 9 + r, s * 9 + r + 1, s * 9 + r + 2) for s in range(3) for r in range(7)]


def _structured(weights: np.ndarray, avail: np.ndarray, size: int, target: int,
                rng: random.Random) -> list[int] | None:
    """A hand of `size` (3n+1) tiles built like a real one: n sets and a pair, each drawn
    in proportion to the belief weights of its tiles, minus one tile (ready); then `target`
    of its tiles swapped for single belief draws, which leaves it about `target` away."""
    n_sets = (size - 1) // 3
    av = avail.copy()
    hand: list[int] = []
    pair = _pick(weights ** 2 * (av >= 2), rng)
    if pair < 0:
        return None
    av[pair] -= 2
    hand += [pair, pair]
    for _ in range(n_sets):
        opts: list[tuple[int, ...]] = []
        ws: list[float] = []
        for t in range(N_TILES):
            if av[t] >= 3:
                opts.append((t, t, t))
                ws.append(weights[t] ** 3 * 0.35)  # pungs are rarer than chows
        for trio in _CHOWS:
            if all(av[t] >= 1 for t in trio):
                opts.append(trio)
                ws.append(weights[trio[0]] * weights[trio[1]] * weights[trio[2]])
        i = _pick(np.array(ws), rng) if opts else -1
        if i < 0:
            return None
        for t in opts[i]:
            av[t] -= 1
        hand += list(opts[i])
    out = hand.pop(rng.randrange(len(hand)))
    av[out] += 1
    for _ in range(target):
        j = rng.randrange(len(hand))
        av[hand[j]] += 1
        t = _pick(weights * av, rng)
        if t < 0:
            return None
        av[t] -= 1
        hand[j] = t
    return hand


def sample_world(state: GameState, seat: int, rng: random.Random, model: Any,
                 tries: int = 20, weights: Any = None) -> GameState:
    """A copy of `state` with the other hands drawn from the belief model and the rest of the
    unseen tiles shuffled into the wall. Each hand is built from sets and a pair at a
    shanten drawn from the model (a declared player is always ready, and its waits avoid
    what it let pass); hands that cannot be built fall back to tile-by-tile draws."""
    from ai.agents.search_agent import determinize
    from engine.shanten import shanten

    s = state.clone()
    kinds, shan = weights if weights is not None else kind_weights(model, state, seat)
    pool = [t for p in range(4) if p != seat for t in s.hands[p]] + list(s.wall)
    flowers = [t for t in pool if t >= N_TILES]
    avail = np.array(tiles.to_counts([t for t in pool if t < N_TILES]), dtype=np.int64)
    order = [(seat + 1 + k) % 4 for k in range(3)]
    rng.shuffle(order)  # no opponent always gets first pick of the tiles
    for p in order:
        k = (p - seat - 1) % 4
        n = len(s.hands[p])
        n_melds = len(s.melds[p])
        hand = None
        if n % 3 == 1:
            declared = s.declared_ting[p]
            safe = safe_against(state, p) if declared else set()
            target = 0 if declared else _pick(shan[k], rng)
            if target < N_SHANTEN - 1:
                best_gap = 99
                for _ in range(tries):
                    # a swap does not always cost a step, so aim one higher after misses
                    h = _structured(kinds[k], avail, n, target + (best_gap < 0), rng)
                    if h is None:
                        break
                    c = tiles.to_counts(h)
                    gap = shanten(c, n_melds) - target
                    if declared:
                        w = waiting_tiles(c, n_melds)
                        if gap or not w or safe.intersection(w):
                            continue
                    if gap == 0:
                        hand = h
                        break
                    if abs(gap) < abs(best_gap):
                        hand, best_gap = h, gap
                    elif gap < 0 and best_gap > 0:
                        best_gap = gap
        if hand is None:
            hand = _draw(kinds[k], avail, n, rng)
        if hand is None:
            return determinize(state, seat, rng, ready=False)
        for t in hand:
            avail[t] -= 1
        s.hands[p] = sorted(hand)
    wall = [t for t in range(N_TILES) for _ in range(int(avail[t]))] + flowers
    rng.shuffle(wall)
    s.wall = wall
    return s


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--hands", type=int, default=20000)
    g.add_argument("--out", type=Path, required=True)
    g.add_argument("--rate", type=float, default=0.35)
    g.add_argument("--start", type=int, default=800_000)
    g.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    t = sub.add_parser("train")
    t.add_argument("--data", type=Path, required=True)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--epochs", type=int, default=10)
    t.add_argument("--device", default="auto")
    args = ap.parse_args()
    if args.cmd == "generate":
        generate(args.hands, args.out, args.workers, args.rate, args.start)
    else:
        print(train(args.data, args.out, args.epochs, device=args.device))


if __name__ == "__main__":
    main()
