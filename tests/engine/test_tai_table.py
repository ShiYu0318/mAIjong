"""The tai table players read (frontend/content/taiTable.ts) says what the engine scores."""

from __future__ import annotations

import re
from pathlib import Path

from engine.hand import MeldType
from engine.score import TAI_NAMES, FlowerWin, WinContext, dealer_tai, score_hand
from tests.engine.test_score import EAST, SOUTH, WEST, ctx, meld

SOURCE = Path(__file__).parents[2] / "frontend/content/taiTable.ts"
ROW = re.compile(r'\{ id: "(T\d\d)", name: "([^"]+)", tai: (\d+),(?: alt: (\d+),)? when: "[^"]+", '
                 r'en: "[^"]+"(?:, not: \[([^\]]*)\])? \},')
ROWS = {m[1]: m for m in ROW.finditer(SOURCE.read_text("utf-8"))}

READY = "123m 456m 789p 234s 67s 55p"  # five chows waiting on 5s and 8s
CHI = [meld(MeldType.CHI, x) for x in ("123m", "456m", "789p", "234s", "678s")]


def wins() -> list[WinContext]:
    """Hands that together score every item except the dealer's."""
    dragons, winds = "中中中 發發發", "東東東 南南南 西西西"
    return [
        ctx(READY, "8s"),
        ctx(READY, "8s", declared_ting=True),
        ctx(READY, "8s", self_draw=True, flowers="夏蘭"),
        ctx(READY, "8s", self_draw=True, declared_ting=True, earth_ting=True),
        ctx(READY, "8s", human=True, declared_ting=True, earth_ting=True),
        ctx(READY, "8s", self_draw=True, heavenly=True, winner=0, dealer=0),
        ctx(READY, "8s", self_draw=True, earthly=True),
        ctx(READY, "8s", rob_kong=True, flowers="春夏秋冬蘭"),
        ctx(READY, "8s", self_draw=True, kong_flower=True, last_tile=True),
        ctx("456m 789p 234s 67s 55p", "8s", melds=(CHI[0],), self_draw=True),
        ctx("5p", "5p", melds=tuple(CHI)),
        ctx("5p", "5p", melds=tuple(CHI), self_draw=True),
        ctx("123m 456m 789p 234s 68s 55p", "7s"),
        ctx("123m 456m 789p 234s 12s 55p", "3s"),
        ctx("123m 456m 789p 234s 678s 5p", "5p"),
        ctx("123m 456m 789p 南南南 東東東 5p", "5p", seat=SOUTH, round_wind=EAST),
        ctx(f"{winds} 123m 456m 北", "北"),
        ctx(f"{winds} 北北 123m 55m", "北"),
        ctx(f"{dragons} 123m 789p 456s 白", "白"),
        ctx(f"{dragons} 白白白 123m 456s 5p", "5p"),
        ctx(f"{winds} {dragons} 白", "白", seat=WEST),
        ctx("111m 222m 333m 456m 789m 5m", "5m"),
        ctx("111m 333m 999m 東東東 發發 中中", "中", self_draw=True),
        ctx("111m 333p 999s 222s 444m 5m", "5m"),
        ctx("111m 333p 999s 222s 456m 5m", "5m"),
        ctx("111m 333p 999s 456s 456m 5m", "5m"),
        ctx("123m 456m 789m 111p 東東 中", None, flowers="春夏秋冬蘭菊竹梅", self_draw=True,
            flower_win=FlowerWin.EIGHT, deal_flower_win=True),
        ctx("123m 456m 789m 111p 東東 中", None, flowers="春夏秋冬蘭菊竹梅", loser=3,
            robbed_from=3, flower_win=FlowerWin.ROB_HELD_SEVEN),
    ]


def test_every_item_is_listed_with_its_name():
    assert SOURCE.read_text("utf-8").count('{ id: "T') == len(ROWS)  # no row was skipped
    assert {i: m[2] for i, m in ROWS.items()} == {
        i: name for i, name in TAI_NAMES.items() if i != "T00"}


def test_values_match_what_the_engine_scores():
    scored: dict[str, set[int]] = {"T01": {dealer_tai(0)}, "T02": {dealer_tai(1) - dealer_tai(0)}}
    for c in wins():
        for i in score_hand(c).items:
            if i.id != "T00":
                scored.setdefault(i.id, set()).add(i.tai)
    listed = {i: {int(v) for v in (m[3], m[4]) if v} for i, m in ROWS.items()}
    assert scored == listed


def test_items_listed_as_exclusive_never_score_together():
    pairs = {(i, o) for i, m in ROWS.items() for o in re.findall(r"T\d\d", m[5] or "")}
    assert pairs and all(o in ROWS for _, o in pairs)
    for c in wins():
        got = {i.id for i in score_hand(c).items}
        assert not {(a, b) for a, b in pairs if a in got and b in got}
