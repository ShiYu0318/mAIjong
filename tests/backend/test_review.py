"""AI review of a seat's own moves: what counts as a decision, the verdicts, and that only
what the seat could see is used."""

from __future__ import annotations

import random
import statistics
import time
from typing import Any

import pytest

from ai.simulate import make_agent, play_hand
from backend.review import judge_decision, review_hand
from engine import tiles
from engine.actions import Action, ActionType, decode_action
from engine.game import GameState, apply_action, get_legal_actions, new_game
from engine.hand import Meld, MeldType
from tests.backend.conftest import auth, register
from tests.backend.test_rooms_ws import create, play_until_game_end


def _records(specs: list[str], seed: int, bots: bool = True) -> list[dict[str, Any]]:
    s, actions = play_hand([make_agent(x, seed + i) for i, x in enumerate(specs)], seed)
    return [{"type": "META", "game_id": s.game_id, "seed": seed, "dealer": 0, "dealer_streak": 0,
             "round_wind": 0, "seats": [{"is_bot": bots}] * 4, "result": s.result,
             "actions": actions, "ruleset": s.ruleset}, *s.events]


def test_accuracy_orders_players_by_strength():
    specs = ["lv5", "lv3", "lv2", "random"]
    acc: dict[str, list[float]] = {x: [] for x in specs}
    for k in range(24):
        table = [specs[(i + k) % 4] for i in range(4)]
        records = _records(table, 900 + k)
        for seat, x in enumerate(table):
            r = review_hand(records, seat)
            assert sum(r["counts"].values()) == len(r["decisions"])
            if r["accuracy"] is not None:
                acc[x].append(r["accuracy"])
    lv5, lv3, lv2, rnd = (statistics.mean(acc[x]) for x in specs)
    assert lv5 > 99 and lv5 > lv3 + 4 and lv3 > lv2 + 3 and lv2 > rnd + 15


def test_forced_moves_are_not_decisions_and_key_steps_are_the_costliest():
    records = _records(["random"] * 4, 41)
    r = review_hand(records, 1)
    s = new_game(41, ruleset=records[0]["ruleset"])
    real = []
    for step, (p, aid) in enumerate(records[0]["actions"]):
        if p == 1 and len(get_legal_actions(s, 1)) > 1:
            real.append(step)
        s, _ = apply_action(s, p, decode_action(aid))
    assert [d["step"] for d in r["decisions"]] == real
    costs = sorted((d["cost"] for d in r["decisions"]), reverse=True)
    by_step = {d["step"]: d for d in r["decisions"]}
    assert [by_step[k]["cost"] for k in r["key_steps"]] == costs[:3]


def _scrambled(s: GameState, seat: int, rng: random.Random) -> GameState:
    """The same position to `seat`: every tile it cannot see is dealt out again."""
    out = s.clone()
    others = [p for p in range(4) if p != seat]
    kongs = [(p, i) for p in others for i, m in enumerate(s.melds[p])
             if m.type is MeldType.AN_KONG]
    number = [t for p in others for t in s.hands[p]] + [t for t in s.wall if t < 34]
    flowers = [t for t in s.wall if t >= 34]
    for p, i in kongs:  # turn a concealed kong into one of another tile
        swap = next((t for t in range(34) if number.count(t) == 4), None)
        if swap is not None:
            old = s.melds[p][i].tiles[0]
            number = [t for t in number if t != swap] + [old] * 4
            out.melds[p][i] = Meld(MeldType.AN_KONG, (swap,) * 4)
    rng.shuffle(number)
    for p in others:
        n = len(s.hands[p])
        out.hands[p], number = sorted(number[:n]), number[n:]
    out.wall = [*number, *flowers]
    rng.shuffle(out.wall)
    return out


@pytest.mark.parametrize("specs", [["lv5"] * 4, ["random", "lv5", "lv3", "lv5"]])
def test_the_review_only_uses_what_the_seat_could_see(specs):
    rng = random.Random(5)
    checked = 0
    for seed in range(60, 66):
        records = _records(specs, seed)
        s = new_game(seed, ruleset=records[0]["ruleset"])
        for p, aid in records[0]["actions"]:
            action = decode_action(aid)
            other = _scrambled(s, p, rng)
            if get_legal_actions(other, p) == get_legal_actions(s, p):
                assert judge_decision(other, p, action) == judge_decision(s, p, action)
                checked += 1
            s, _ = apply_action(s, p, action)
    assert checked > 200


def _turn(hand: str, **kw: Any) -> GameState:
    s = new_game(1)
    s.hands[0] = sorted(tiles.parse(hand))
    s.last_draw = None
    s.flowers = [[] for _ in range(4)]
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def test_letting_a_win_go_is_the_costliest_move():
    s = _turn("111m234m567m234p678s99s")
    d = judge_decision(s, 0, Action(ActionType.DISCARD, s.hands[0][0]))
    assert d is not None and d["kind"] == "win" and d["cost"] == 1
    assert d["verdict"] == "questionable" and d["reasons"] == ["missed_win"]
    d = judge_decision(s, 0, Action(ActionType.HU))
    assert d is not None and d["verdict"] == "best"


def test_breaking_a_ready_hand_is_questionable_and_says_why():
    s = _turn("111m234m567m234p67s99s東")
    east = 27
    d = judge_decision(s, 0, Action(ActionType.DISCARD, 0))
    assert d is not None and d["verdict"] == "questionable" and "shanten" in d["reasons"]
    assert d["suggested"] == {"action_type": "TING", "tile": east}
    assert (d["ai"]["shanten"], d["mine"]["shanten"]) == (0, 1)
    # keeping the wait but not declaring is a matter of taste
    d = judge_decision(s, 0, Action(ActionType.DISCARD, east))
    assert d is not None and d["verdict"] == "fine" and d["reasons"] == ["declare"]


def test_moves_made_by_the_clock_are_left_out_for_people_only():
    records = _records(["lv3"] * 4, 71, bots=False)
    whole = review_hand(records, 0)
    first = next(d for d in whole["decisions"] if d["chosen"]["action_type"] == "DISCARD")
    ev = [e for e in records[1:] if e["player"] == 0 and e["type"] in ("DISCARD", "TING")
          and e["tile"] == first["chosen"]["tile"]][0]
    ev["ai_decision"] = {"timeout": True, "chosen": ev["action_id"]}
    r = review_hand(records, 0)
    assert r["automatic"] == 1 and len(r["decisions"]) == len(whole["decisions"]) - 1
    records[0]["seats"] = [{"is_bot": True}] * 4
    assert review_hand(records, 0)["automatic"] == 0


def test_review_endpoint(client):
    token, user = register(client)
    room = create(client, [None, 1, 3, 3], token)
    j = client.post(f"/api/v1/rooms/{room['room_id']}/join", json={}, headers=auth(token)).json()
    with client.websocket_connect(f"/ws/game/{room['room_id']}?token={j['ws_token']}") as ws:
        ws.receive_json()
        client.post(f"/api/v1/rooms/{room['room_id']}/start", headers=auth(token))
        play_until_game_end(ws, j["seat"], [])
    gid = client.get(f"/api/v1/users/{user['id']}/games", headers=auth(token)).json()[0]["id"]
    t0 = time.perf_counter()
    r = client.get(f"/api/v1/games/{gid}/review?seat={j['seat']}")
    assert r.status_code == 200 and time.perf_counter() - t0 < 2
    body = r.json()
    frames = client.get(f"/api/v1/games/{gid}/frames").json()["frames"]
    for d in body["decisions"]:  # a decision's step is the frame it was made in
        assert frames[d["step"] + 1]["actor"] == j["seat"]
        assert frames[d["step"] + 1]["action"] == d["chosen"]
    assert client.get(f"/api/v1/games/{gid}/review?seat=4").status_code == 422
    assert client.get(f"/api/v1/games/{gid}/review").status_code == 422
    assert client.get("/api/v1/games/nope/review?seat=0").status_code == 404
