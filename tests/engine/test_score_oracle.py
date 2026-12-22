"""Cross-check the tai scorer against a second implementation, written straight from the
published 神來也 tai table (docs/RULES.md) and sharing no code with engine/score.py."""

from __future__ import annotations

import random
from collections import Counter

from engine.hand import Meld, MeldType
from engine.score import WinContext, score_hand

M = MeldType


def _splits(c: Counter[int], need: int):
    """Every way to split counts into `need` groups, as tuples of tiles."""
    t = next((x for x in range(34) if c[x]), None)
    if t is None:
        if need == 0:
            yield []
        return
    options = [(t, t, t)]
    if t < 27 and t % 9 < 7:
        options.append((t, t + 1, t + 2))
    for g in options:
        take = Counter(g)
        if all(c[x] >= n for x, n in take.items()):
            for rest in _splits(c - take, need - 1):
                yield [g, *rest]


def _full(tiles: list[int], need: int) -> list[tuple[int, list[tuple[int, ...]]]]:
    c = Counter(tiles)
    return [(p, s) for p in range(34) if c[p] >= 2
            for s in _splits(c - Counter({p: 2}), need)]


def oracle(x: WinContext) -> int:
    need = 5 - len(x.melds)
    assert x.win_tile is not None
    before = list(x.concealed)
    before.remove(x.win_tile)
    waits = [t for t in range(34) if before.count(t) < 4 and _full([*before, t], need)]
    closed = all(m.type is M.AN_KONG for m in x.melds)
    every = list(x.concealed) + [t for m in x.melds for t in m.tiles]
    suits = {t // 9 for t in every if t < 27}
    honors = any(t >= 27 for t in every)
    best = 0
    for pair, groups in _full(list(x.concealed), need):
        # the winning tile may sit in the pair or in any group containing it
        spots = [None] * (pair == x.win_tile) + [g for g in set(groups) if x.win_tile in g]
        sets = [g[0] for g in groups if g[0] == g[1]] + [
            m.tiles[0] for m in x.melds if m.type is not M.CHI]
        runs = 5 - len(sets)
        for spot in spots:
            tai = 0
            if closed:
                tai += 3 if x.self_draw else 1  # 門清一摸三 / 門清
            elif x.self_draw:
                tai += 1
            tai += x.declared_ting
            winds, dragons = [t for t in sets if 27 <= t < 31], [t for t in sets if t >= 31]
            if len(winds) == 4:
                tai += 16
            else:
                tai += 8 * (len(winds) == 3 and 27 <= pair < 31)
                tai += (27 + x.round_wind in winds) + (27 + x.seat_wind in winds)
            if len(dragons) == 3:
                tai += 8
            elif len(dragons) == 2 and pair >= 31:
                tai += 4
            else:
                tai += len(dragons)
            if not suits:
                tai += 8  # 字一色, without 碰碰胡
            else:
                tai += 4 * (runs == 0)
                if len(suits) == 1:
                    tai += 4 if honors else 8
            own = sum(g[0] == g[1] for g in groups) + sum(m.type is M.AN_KONG for m in x.melds)
            if x.tile_from_other and spot and spot[0] == spot[1]:
                own -= 1  # finished by someone else's tile
            tai += {3: 2, 4: 5, 5: 8}.get(own, 0)
            if len(x.melds) == 5 and closed is False and all(
                    m.type is not M.AN_KONG for m in x.melds):
                tai += 1 if x.self_draw else 2  # 半求 / 全求, instead of 單釣
            elif len(waits) == 1:
                run = spot is not None and spot[0] != spot[1]
                tai += spot is None or (run and (
                    x.win_tile == spot[1] or (x.win_tile == spot[2] and spot[0] % 9 == 0)
                    or (x.win_tile == spot[0] and spot[2] % 9 == 8)))
            open_ended = pair != x.win_tile and all(
                g[0] != g[1] and x.win_tile != g[1]
                and not (x.win_tile == g[2] and g[0] % 9 == 0)
                and not (x.win_tile == g[0] and g[2] % 9 == 8)
                for g in groups if x.win_tile in g)
            if runs == 5 and pair < 27 and not x.flowers and not x.self_draw and open_ended:
                tai += 2  # 平胡
            best = max(best, tai)
    for base in (34, 38):
        mine = [f for f in x.flowers if base <= f < base + 4]
        best += 2 if len(mine) == 4 else (base + x.seat_wind in mine)
    return best


def _random_win(rng: random.Random) -> WinContext | None:
    """A legal winning hand, biased towards honours, single suits and triplets."""
    style = rng.choice(["any", "suit", "honors", "triplets", "runs"])
    suit = rng.randrange(3) * 9
    number = list(range(suit, suit + 9)) if style == "suit" else list(range(27))
    kinds = list(range(27, 34)) if style == "honors" else number + (
        [] if style == "runs" else list(range(27, 34)))
    groups: list[tuple[int, ...]] = []
    for _ in range(5):
        run = style != "honors" and rng.random() < {"triplets": 0.1, "runs": 1}.get(style, 0.55)
        t = rng.choice([n for n in number if n % 9 < 7]) if run else rng.choice(kinds)
        groups.append((t, t + 1, t + 2) if run else (t, t, t))
    pair = rng.choice(kinds)
    used = Counter(t for g in groups for t in g) + Counter({pair: 2})
    if max(used.values()) > 4:
        return None
    n_melds = rng.choice([0, 0, 1, 2, 3, 4, 5])
    melds = []
    for g in groups[:n_melds]:
        kind = M.CHI if g[0] != g[1] else rng.choice([M.PON, M.AN_KONG, M.MING_KONG])
        if kind in (M.AN_KONG, M.MING_KONG):
            if used[g[0]] > 3:
                kind = M.PON
            else:
                used[g[0]] += 1
                g = (*g, g[0])
        melds.append(Meld(kind, g))
    concealed = sorted([t for g in groups[n_melds:] for t in g] + [pair, pair])
    self_draw = rng.random() < 0.5
    return WinContext(
        winner=1, dealer=0, dealer_streak=0, seat_wind=rng.randrange(4),
        round_wind=rng.randrange(4), concealed=tuple(concealed), melds=tuple(melds),
        flowers=tuple(rng.sample(range(34, 42), rng.choice([0, 0, 1, 3, 5]))),
        win_tile=rng.choice(concealed), loser=None if self_draw else 2, self_draw=self_draw,
        tile_from_other=not self_draw, declared_ting=rng.random() < 0.3,
    )


def test_scores_match_an_independent_implementation():
    rng = random.Random(16)
    seen: Counter[str] = Counter()
    n = 0
    while n < 3000:
        x = _random_win(rng)
        if x is None:
            continue
        n += 1
        got = score_hand(x)
        assert got.tai == oracle(x), (x, [(i.name, i.tai) for i in got.items])
        seen.update({i.id for i in got.items})
    # the sample must actually reach every shape-based tai
    shape = {f"T{i:02d}" for i in (3, 4, 5, 6, 7, 8, 9, 10, 11, *range(19, 36))}
    assert shape <= set(seen), shape - set(seen)
