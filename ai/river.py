"""River reader: an opponent's concealed tiles from what everybody can see, shared between
Taiwanese 16-tile self-play and Tenhou (Japanese riichi) Phoenix-table human logs.

Both games use the same 34 tile kinds, so one public view describes a player in either:
their river split into four stretches of the hand and into hand-cut / drawn-and-cut tiles,
their exposed melds, whether they have declared (ready / riichi), and how many copies of
each kind are visible on the table. The target is the kinds left in their concealed hand.
Riichi-specific rules (furiten, yaku) change how people play, so the Tenhou logs are only
used to pre-train this reader, which is then fine-tuned on 16-tile games and judged there.

    uv run python -m ai.river taiwan --hands 20000 --out data/river/tw.npz
    uv run python -m ai.river tenhou --logs data/tenhou/logs --out data/river/th.npz
    uv run python -m ai.river compare --tw data/river/tw.npz --th data/river/th.npz

See docs/RESEARCH_BELIEF_SEARCH.md (Tenhou transfer).
"""

from __future__ import annotations

import argparse
import gzip
import os
import random
import re
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

N = 34
N_STAGES = 4  # river positions 0-5, 6-11, 12-17, 18+
N_FEATURES = N * N_STAGES * 2 + N + N + 4


def _stage(i: int) -> int:
    return min(N_STAGES - 1, i // 6)


@dataclass
class Seat:
    river: list[tuple[int, bool]] = field(default_factory=list)  # (kind, drawn-and-cut)
    melds: list[int] = field(default_factory=list)  # exposed tile kinds
    declared: bool = False
    hand: list[int] = field(default_factory=list)  # concealed kinds (the label)


def features(seats: list[Seat], p: int) -> np.ndarray:
    """Public view of player `p` (any seat may look at it)."""
    x = np.zeros(N_FEATURES, dtype=np.float32)
    s = seats[p]
    for i, (k, tsumo) in enumerate(s.river):
        x[(_stage(i) * 2 + int(tsumo)) * N + k] += 1
    o = N * N_STAGES * 2
    for k in s.melds:
        x[o + k] += 1
    o += N
    for q in seats:
        for k, _ in q.river:
            x[o + k] += 1
        for k in q.melds:
            x[o + k] += 1
    o += N
    x[o] = float(s.declared)
    x[o + 1] = len(s.river) / 20.0
    x[o + 2] = len(s.melds) / 12.0
    x[o + 3] = sum(len(q.river) for q in seats) / 80.0
    return x


def unseen(x: np.ndarray) -> np.ndarray:
    """Copies of each kind not on the table (the hand comes from these)."""
    o = N * N_STAGES * 2 + N
    return np.maximum(0, 4 - x[o:o + N])


def _record(seats: list[Seat], p: int, xs: list, ys: list) -> None:
    if len(seats[p].hand) % 3 != 1:
        return
    xs.append(features(seats, p))
    y = np.zeros(N, dtype=np.uint8)
    for k in seats[p].hand:
        y[k] += 1
    ys.append(y)


# ------------------------------------------------------------------ Taiwanese self-play
def _tw_chunk(args: tuple[list[int], float]) -> tuple[np.ndarray, np.ndarray]:
    from ai.belief import POOL
    from ai.simulate import make_agent
    from engine.game import Phase, acting_players, apply_action, get_legal_actions, new_game
    from engine.hand import MeldType

    seeds, rate = args
    xs: list = []
    ys: list = []
    for seed in seeds:
        rng = random.Random(seed)
        agents = [make_agent(POOL[(seed + p) % len(POOL)], seed * 4 + p) for p in range(4)]
        st = new_game(seed=seed)
        while st.phase is not Phase.ENDED:
            p = acting_players(st)[0]
            st, _ = apply_action(st, p, agents[p].act(st, p, get_legal_actions(st, p)))
            if st.phase is Phase.ENDED or rng.random() >= rate:
                continue
            seats = _tw_seats(st, MeldType)
            for q in range(4):
                _record(seats, q, xs, ys)
    return np.array(xs, dtype=np.float32), np.array(ys, dtype=np.uint8)


def _tw_seats(st: Any, meld_type: Any) -> list[Seat]:
    seats = [Seat() for _ in range(4)]
    last_draw: list[int | None] = [None] * 4
    for ev in st.events:
        t, p, tile = ev["type"], ev["player"], ev["tile"]
        if t == "DRAW" and tile is not None and tile < N:
            last_draw[p] = tile
        elif t in ("DISCARD", "TING") and tile is not None:
            seats[p].river.append((tile, tile == last_draw[p]))
            last_draw[p] = None
            if t == "TING":
                seats[p].declared = True
        elif t in ("PON", "CHI", "KONG", "CHI_LOW", "CHI_MID", "CHI_HIGH", "MING_KONG"):
            last_draw[p] = None
    # rivers keep claimed tiles in the event log; the state drops them, so rebuild from it
    for p in range(4):
        kept = list(st.discards[p])
        river: list[tuple[int, bool]] = []
        j = 0
        for k, tsumo in seats[p].river:
            if j < len(kept) and kept[j] == k:
                river.append((k, tsumo))
                j += 1
        seats[p].river = river
        seats[p].melds = [t for m in st.melds[p] if m.type is not meld_type.AN_KONG
                          for t in m.tiles if t is not None and t < N]
        seats[p].hand = [t for t in st.hands[p] if t < N]
    return seats


def taiwan(hands: int, out: Path, workers: int, rate: float = 0.12, start: int = 900_000) -> None:
    seeds = list(range(start, start + hands))
    per = max(1, hands // (workers * 4))
    jobs = [(seeds[i:i + per], rate) for i in range(0, len(seeds), per)]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        parts = [p for p in ex.map(_tw_chunk, jobs) if len(p[0])]
    x = np.concatenate([p[0] for p in parts])
    y = np.concatenate([p[1] for p in parts])
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, x=x, y=y)
    print(f"{len(x)} samples from {hands} hands in {time.time() - t0:.0f}s → {out}")


# ------------------------------------------------------------------ Tenhou mjlog
# Tenhou kinds: man 0-8, pin 9-17, sou 18-26, ESWN 27-30, haku 31, hatsu 32, chun 33.
# Engine kinds: man 0-8, sou 9-17, pin 18-26, ESWN 27-30, chun 31, hatsu 32, haku 33.
_TH2TW = list(range(9)) + list(range(18, 27)) + list(range(9, 18)) + [27, 28, 29, 30, 33, 32, 31]
_TAG = re.compile(r"<(\w+)([^>]*)/?>")
_ATTR = re.compile(r'(\w+)="([^"]*)"')
_DRAW = {"T": 0, "U": 1, "V": 2, "W": 3}
_DISC = {"D": 0, "E": 1, "F": 2, "G": 3}


def _meld(m: int) -> tuple[list[int], int | None, str]:
    """Tiles (136 ids) of a Tenhou meld code, the claimed tile, and its kind."""
    if m & 0x4:  # chi
        t = m >> 10
        r = t % 3
        t //= 3
        t = (t // 7 * 9 + t % 7) * 4
        ts = [t + ((m >> 3) & 3), t + 4 + ((m >> 5) & 3), t + 8 + ((m >> 7) & 3)]
        return ts, ts[r], "chi"
    if m & 0x8:  # pon
        unused = (m >> 5) & 3
        t = m >> 9
        r = t % 3
        t = t // 3 * 4
        ts = [t + i for i in range(4) if i != unused]
        return ts, ts[r], "pon"
    if m & 0x10:  # added kan
        added = (m >> 5) & 3
        t = (m >> 9) // 3 * 4
        return [t + added], None, "kakan"
    hai0 = m >> 8
    t = hai0 // 4 * 4
    if m & 3:
        return [t, t + 1, t + 2, t + 3], hai0, "minkan"
    return [t, t + 1, t + 2, t + 3], None, "ankan"


def parse_mjlog(xml: str, rng: random.Random, rate: float) -> tuple[list, list]:
    xs: list = []
    ys: list = []
    seats: list[Seat] = []
    hands: list[list[int]] = []
    last_draw: list[int | None] = []
    last_disc: tuple[int, int] | None = None
    live = False
    for tag, rest in _TAG.findall(xml):
        if tag == "INIT":
            a = dict(_ATTR.findall(rest))
            hands = [[int(v) for v in a[f"hai{p}"].split(",")] for p in range(4)]
            seats = [Seat() for _ in range(4)]
            last_draw = [None] * 4
            last_disc = None
            live = True
            continue
        if not live:
            continue
        if tag in ("AGARI", "RYUUKYOKU"):
            live = False
            continue
        if tag[0] in _DRAW and tag[1:].isdigit():
            p, t = _DRAW[tag[0]], int(tag[1:])
            hands[p].append(t)
            last_draw[p] = t
        elif tag[0] in _DISC and tag[1:].isdigit():
            p, t = _DISC[tag[0]], int(tag[1:])
            hands[p].remove(t)
            seats[p].river.append((_TH2TW[t // 4], t == last_draw[p]))
            last_draw[p] = None
            last_disc = (p, t)
            if rng.random() < rate:
                for q in range(4):
                    seats[q].hand = [_TH2TW[v // 4] for v in hands[q]]
                    _record(seats, q, xs, ys)
        elif tag == "N":
            a = dict(_ATTR.findall(rest))
            p, m = int(a["who"]), int(a["m"])
            ts, called, kind = _meld(m)
            if kind in ("chi", "pon", "minkan"):
                for v in ts:
                    if v != called:
                        hands[p].remove(v)
                if last_disc is not None and seats[last_disc[0]].river:
                    seats[last_disc[0]].river.pop()  # a claimed tile leaves the river
                seats[p].melds += [_TH2TW[v // 4] for v in ts]
            elif kind == "kakan":
                hands[p].remove(ts[0])
                seats[p].melds.append(_TH2TW[ts[0] // 4])
            else:  # concealed kan: hidden kinds, like the 16-tile view
                for v in ts:
                    hands[p].remove(v)
            last_draw[p] = None
        elif tag == "REACH":
            a = dict(_ATTR.findall(rest))
            if a.get("step") == "1":
                seats[int(a["who"])].declared = True
    return xs, ys


def _th_chunk(args: tuple[list[str], float, int]) -> tuple[np.ndarray, np.ndarray]:
    paths, rate, seed = args
    rng = random.Random(seed)
    xs: list = []
    ys: list = []
    for path in paths:
        try:
            x, y = parse_mjlog(gzip.decompress(Path(path).read_bytes()).decode(), rng, rate)
        except (ValueError, KeyError):
            continue  # a log this parser does not understand
        xs += x
        ys += y
    return np.array(xs, dtype=np.float32).reshape(-1, N_FEATURES), np.array(ys, dtype=np.uint8)


def tenhou(logs: Path, out: Path, workers: int, rate: float = 0.25) -> None:
    paths = sorted(str(p) for p in logs.glob("*.xml.gz"))
    per = max(1, len(paths) // (workers * 4))
    jobs = [(paths[i:i + per], rate, i) for i in range(0, len(paths), per)]
    with ProcessPoolExecutor(workers) as ex:
        parts = [p for p in ex.map(_th_chunk, jobs) if len(p[0])]
    x = np.concatenate([p[0] for p in parts])
    y = np.concatenate([p[1] for p in parts])
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, x=x, y=y)
    print(f"{len(x)} samples from {len(paths)} logs → {out}")


# ------------------------------------------------------------------ model
def build_model(hidden: int = 512) -> Any:
    import torch

    return torch.nn.Sequential(
        torch.nn.Linear(N_FEATURES, hidden), torch.nn.ReLU(),
        torch.nn.Linear(hidden, hidden), torch.nn.ReLU(),
        torch.nn.Linear(hidden, hidden), torch.nn.ReLU(),
        torch.nn.Linear(hidden, N))


def _scale() -> np.ndarray:
    s = np.ones(N_FEATURES, dtype=np.float32)
    s[N * N_STAGES * 2:N * N_STAGES * 2 + 2 * N] = 0.25
    return s


def nll(model: Any, x: Any, y: Any) -> tuple[Any, Any]:
    """Per-tile NLL of the true hand, and of the unseen-copies baseline."""
    import torch

    o = N * N_STAGES * 2 + N
    avail = (4 - x[:, o:o + N] / 0.25).clamp(min=0)
    mask = avail > 0
    logp = torch.log_softmax(model(x).masked_fill(~mask, -1e9), dim=-1)
    n = y.sum(-1).clamp(min=1)
    loss = -(y * logp).sum(-1) / n
    base = -(y * torch.log((avail / avail.sum(-1, keepdim=True)).clamp(min=1e-9))).sum(-1) / n
    return loss.mean(), base.mean()


def fit(model: Any, x: Any, y: Any, xv: Any, yv: Any, epochs: int, lr: float, dev: str,
        label: str) -> float:
    import torch

    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    best = float("inf")
    for ep in range(1, epochs + 1):
        model.train()
        perm = torch.randperm(len(x))
        for i in range(0, len(x), 1024):
            ix = perm[i:i + 1024]
            loss, _ = nll(model, x[ix].to(dev), y[ix].to(dev))
            opt.zero_grad()
            loss.backward()
            opt.step()
        sched.step()
        model.eval()
        with torch.no_grad():
            tot = np.zeros(2)
            for i in range(0, len(xv), 8192):
                v, b = nll(model, xv[i:i + 8192].to(dev), yv[i:i + 8192].to(dev))
                tot += np.array([float(v), float(b)]) * len(xv[i:i + 8192])
            v, b = tot / len(xv)
        best = min(best, v)
        print(f"[{label}] epoch {ep}: NLL {v:.4f} (uniform {b:.4f})", flush=True)
    return best


def _tensors(path: Path) -> tuple[Any, Any]:
    import torch

    d = np.load(path)
    return torch.from_numpy(d["x"] * _scale()), torch.from_numpy(d["y"].astype(np.float32))


def compare(tw: Path, th: Path, epochs: int, device: str, sizes: list[int]) -> None:
    """16-tile validation NLL: trained on 16-tile data only vs pre-trained on Tenhou first,
    at several amounts of 16-tile data."""
    import torch

    from ai.training.device import pick_device

    dev = pick_device(device)
    x, y = _tensors(tw)
    g = torch.Generator().manual_seed(0)
    perm = torch.randperm(len(x), generator=g)
    n_val = max(5000, len(x) // 10)
    xv, yv = x[perm[:n_val]], y[perm[:n_val]]
    xt, yt = x[perm[n_val:]], y[perm[n_val:]]
    xh, yh = _tensors(th)
    torch.manual_seed(0)
    pre = build_model().to(dev)
    hp = torch.randperm(len(xh))
    hv = hp[: max(5000, len(xh) // 20)]
    fit(pre, xh, yh, xh[hv], yh[hv], epochs, 1e-3, dev, "tenhou pre-train (tenhou val)")
    pre_state = {k: v.clone() for k, v in pre.state_dict().items()}
    with torch.no_grad():
        zero, base = nll(pre, xv.to(dev), yv.to(dev))
    print(f"tenhou model on 16-tile val, no fine-tune: NLL {float(zero):.4f} "
          f"(uniform {float(base):.4f})")
    for n in sizes:
        n = min(n, len(xt))
        torch.manual_seed(1)
        scratch = build_model().to(dev)
        a = fit(scratch, xt[:n], yt[:n], xv, yv, epochs, 1e-3, dev, f"scratch n={n}")
        torch.manual_seed(1)
        tuned = build_model().to(dev)
        tuned.load_state_dict(pre_state)
        b = fit(tuned, xt[:n], yt[:n], xv, yv, epochs, 3e-4, dev, f"pretrained n={n}")
        print(f"== n={n}: scratch {a:.4f}  pretrained+finetune {b:.4f}  gain {a - b:+.4f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = max(1, (os.cpu_count() or 2) - 1)
    a = sub.add_parser("taiwan")
    a.add_argument("--hands", type=int, default=20000)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--workers", type=int, default=w)
    b = sub.add_parser("tenhou")
    b.add_argument("--logs", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--workers", type=int, default=w)
    c = sub.add_parser("compare")
    c.add_argument("--tw", type=Path, required=True)
    c.add_argument("--th", type=Path, required=True)
    c.add_argument("--epochs", type=int, default=8)
    c.add_argument("--device", default="auto")
    c.add_argument("--sizes", default="20000,100000,1000000")
    args = ap.parse_args()
    if args.cmd == "taiwan":
        taiwan(args.hands, args.out, args.workers)
    elif args.cmd == "tenhou":
        tenhou(args.logs, args.out, args.workers)
    else:
        compare(args.tw, args.th, args.epochs, args.device, [int(s) for s in args.sizes.split(",")])


if __name__ == "__main__":
    main()
