"""AI review of one seat's own moves in a finished hand.

Every real decision (more than one legal action, made by the player and not by the clock or
a stand-in bot) is compared with the choice of the Lv5 rule agent in the same position,
using only what that seat could see. How the hand ended is never looked at.

The cost of a move is measured in steps from ready (shanten), 0 = as good as the AI's
choice, 1 = a full step or a missed win:
  + steps further from ready than after the AI's choice
  + `LIVE_WEIGHT` x the share of useful tiles given up, when equally far from ready
    (for ready hands: tiles x points, so a dearer wait can make up for a narrower one)
  + extra deal-in danger x how much the AI would be defending here
  + small fixed amounts for calls, where the AI's preference is a rule of thumb
A decision earns 100% at no cost, falling evenly to 0% at `NO_CREDIT`; the accuracy of a
hand is the average. It says how closely the play matches this AI's opinion, which is not
the same as the truth. Averages over self-play hands: Lv5 100 (it is the yardstick), Lv3 about 90,
Lv2 about 82, random moves about 50.
"""

from __future__ import annotations

from typing import Any

from ai.agents import LEVEL5_PARAMS
from ai.agents.rule_agent import RuleAgent
from ai.danger import suspected_threats
from ai.explainability.candidate_scorer import CandidateScore, score_all_discards
from backend.replay import header, start_state
from engine import tiles
from engine.actions import Action, ActionType, decode_action, encode_action
from engine.game import GameState, Phase, apply_action, get_legal_actions
from engine.shanten import shanten, shanten_after_discards

BEST, FINE = 0.02, 0.15  # highest cost that still counts as "best" / "fine"
NO_CREDIT = 0.5
LIVE_WEIGHT = 0.5
CALL_SKIPPED = 0.3  # let a call go that brings the hand closer, two steps or less from ready
CALL_SKIPPED_FAR = 0.12  # ... further away, where staying closed is a fair choice too
CALL_IDLE = 0.3  # a call that opens the hand without bringing it closer
CALL_OTHER = 0.1  # another call than the AI's that gets equally close
KONG_SKIPPED = 0.1
NOT_DECLARED = LEVEL5_PARAMS.ting_bonus / LEVEL5_PARAMS.w_shanten
KEY_DECISIONS = 3

_CHI_OFFSETS = {ActionType.CHI_LOW: (-2, -1), ActionType.CHI_MID: (-1, 1),
                ActionType.CHI_HIGH: (1, 2)}


def _verdict(cost: float) -> str:
    return "best" if cost <= BEST else "fine" if cost <= FINE else "questionable"


def _threat(state: GameState, seat: int) -> str | None:
    """Why the AI is defending: the same signs, in the same order, as the rule agent."""
    if any(state.declared_ting[p] for p in range(4) if p != seat):
        return "declared"
    if suspected_threats(state, seat, LEVEL5_PARAMS.threat_melds, LEVEL5_PARAMS.threat_turn):
        return "suspected"
    return "late" if state.drawable() < LEVEL5_PARAMS.late_wall else None


def _step(state: GameState, seat: int, action: Action) -> dict[str, Any]:
    """Hand progress after a call, a kong or a pass."""
    counts = tiles.to_counts(state.hands[seat])
    n = len(state.melds[seat])
    if action.type is ActionType.PASS:
        return {"shanten": shanten(counts, n)}
    if action.type is ActionType.KONG:
        assert action.tile is not None
        concealed = state.phase is Phase.DISCARD and counts[action.tile] == 4
        added = state.phase is Phase.DISCARD and not concealed
        counts[action.tile] = 0
        return {"shanten": shanten(counts, n if added else n + 1)}
    assert state.last_discard is not None
    t = state.last_discard[1]
    for o in _CHI_OFFSETS.get(action.type, (0, 0)):  # a pon takes two of the tile itself
        counts[t + o] -= 1
    return {"shanten": min(shanten_after_discards(counts, n + 1).values())}


def _discard_cost(state: GameState, mine: CandidateScore, ai: CandidateScore,
                  agent: RuleAgent) -> tuple[float, dict[str, Any], dict[str, Any], list[str]]:
    P = agent.params
    fold = agent.last_fold

    def risk(c: CandidateScore) -> float:
        """Danger as the agent weighed it: what is left of its score after the hand value."""
        value = -P.w_shanten * c.shanten_after + P.w_live * c.uke_count + \
            (P.honor_discard if tiles.is_honor(c.tile) else 0.0)
        return max(0.0, value - c.agent_score) if fold else 0.0

    def facts(c: CandidateScore) -> dict[str, Any]:
        return {"tile": c.tile, "shanten": c.shanten_after, "live": c.uke_count,
                "danger": round(risk(c) / fold, 2) if fold else 0.0, "tai": c.best_tai,
                "waits": c.waits}

    def worth(c: CandidateScore) -> float:
        if c.shanten_after != 0:
            return c.uke_count
        return c.uke_count * (state.rules.base_points + state.rules.tai_points * (c.best_tai or 0))

    reasons = []
    steps = mine.shanten_after - ai.shanten_after
    cost = float(steps)
    if steps > 0:
        reasons.append("shanten")
    elif steps == 0:
        top = max(worth(mine), worth(ai))
        lost = (worth(ai) - worth(mine)) / top if top else 0.0
        cost += LIVE_WEIGHT * lost
        if ai.uke_count > mine.uke_count:
            reasons.append("live")
        if (ai.best_tai or 0) > (mine.best_tai or 0):
            reasons.append("tai")
    extra = (risk(mine) - risk(ai)) / P.w_shanten
    cost += extra
    if extra > BEST:
        reasons.insert(0 if extra > cost / 2 else len(reasons), "danger")
    return cost, facts(mine), facts(ai), reasons


def judge_decision(state: GameState, seat: int, action: Action) -> dict[str, Any] | None:
    """One decision from the seat's point of view, before it is applied; None if there was
    nothing to decide."""
    legal = get_legal_actions(state, seat)
    if len(legal) < 2:
        return None
    agent = RuleAgent(0.0, 0, params=LEVEL5_PARAMS)
    can_win = Action(ActionType.HU) in legal
    called = state.last_discard[1] if state.phase is not Phase.DISCARD and state.last_discard \
        else state.rob_kong[1] if state.rob_kong else None
    out: dict[str, Any] = {"kind": "call" if called is not None else "discard", "called": called,
                           "threat": None}

    if can_win:
        took = action.type is ActionType.HU
        return _entry(out, 0.0 if took else 1.0, action, Action(ActionType.HU),
                      [] if took else ["missed_win"], kind="win")

    if state.phase is not Phase.DISCARD:
        scores = agent.scores(state, seat, legal)
        top = max(scores.values())
        # equally good calls (two ways to chow) all count as the AI's choice
        best = action if scores[action] == top else next(a for a in legal if scores[a] == top)
        mine, ai = _step(state, seat, action), _step(state, seat, best)
        before = _step(state, seat, Action(ActionType.PASS))["shanten"]
        cost, reasons = 0.0, []
        if best != action:
            if mine["shanten"] > before:
                cost, reasons = float(mine["shanten"] - ai["shanten"]), ["call_back"]
            elif action.type is ActionType.PASS:
                if ai["shanten"] < before:
                    cost = CALL_SKIPPED if ai["shanten"] < 2 else CALL_SKIPPED_FAR
                    reasons = ["call_skipped"]
                elif best.type is ActionType.KONG:
                    cost, reasons = KONG_SKIPPED, ["kong_skipped"]
                else:
                    cost, reasons = CALL_SKIPPED_FAR, ["value_pon"]
            elif best.type is ActionType.PASS:
                cost, reasons = CALL_IDLE, ["call_idle"]
            else:
                cost = max(CALL_OTHER, float(mine["shanten"] - ai["shanten"]))
                reasons = ["shanten"] if mine["shanten"] > ai["shanten"] else ["call_other"]
        return _entry(out, cost, action, best, reasons, mine, ai, before=before)

    cands = score_all_discards(state, seat, agent)
    fold = agent.last_fold
    # the agent is indifferent between equal scores: suggest the dearer hand of those
    pick = max(cands, key=lambda c: (
        round(c.agent_score + c.can_declare * LEVEL5_PARAMS.ting_bonus, 3), c.best_tai or 0))
    kongs = [a for a in legal if a.type is ActionType.KONG]
    scores = agent.scores(state, seat, legal) if kongs else {}
    good_kong = next((a for a in kongs if scores[a] > 0), None)
    if action.type is ActionType.KONG:
        if scores[action] > 0:
            return _entry(out, 0.0, action, action, [], kind="kong")
        mine = _step(state, seat, action)
        ai = {"tile": pick.tile, "shanten": pick.shanten_after, "live": pick.uke_count}
        return _entry(out, max(1.0, float(mine["shanten"] - pick.shanten_after)), action,
                      _discard(pick), ["kong_breaks"], mine, ai, kind="kong")

    chosen = next(c for c in cands if c.tile == action.tile)
    if fold:
        out["threat"] = _threat(state, seat)
    cost, mine, ai, reasons = _discard_cost(state, chosen, pick, agent)
    if out["threat"] and pick.shanten_after > min(c.shanten_after for c in cands):
        reasons.append("fold")
    if chosen.can_declare and action.type is ActionType.DISCARD:
        cost += NOT_DECLARED
        reasons.append("declare")
    if good_kong is not None and max(cost, 0.0) < KONG_SKIPPED:
        return _entry(out, KONG_SKIPPED, action, good_kong, ["kong_skipped"], mine,
                      _step(state, seat, good_kong), kind="kong")
    return _entry(out, cost, action, _discard(pick), reasons, mine, ai)


def _discard(c: CandidateScore) -> Action:
    return Action(ActionType.TING if c.can_declare else ActionType.DISCARD, c.tile)


def _entry(base: dict[str, Any], cost: float, action: Action, best: Action, reasons: list[str],
           mine: dict[str, Any] | None = None, ai: dict[str, Any] | None = None,
           **extra: Any) -> dict[str, Any]:
    cost = round(min(1.0, max(0.0, cost)), 3)
    verdict = _verdict(cost)
    return {**base, "verdict": verdict, "cost": cost, "chosen": action.to_dict(),
            "suggested": best.to_dict(), "mine": mine, "ai": ai,
            # a move that matches the AI's in value needs no fault pointed out
            "reasons": [] if verdict == "best" else reasons, **extra}


def _automatic(records: dict[int, dict[str, Any]], seq: int, seat: int, aid: int) -> bool:
    """Played by the clock or a stand-in: the server keeps its scores with the event."""
    ev = records.get(seq)
    return ev is not None and ev.get("player") == seat and "ai_decision" in ev \
        and ev["ai_decision"].get("chosen") == aid


def review_hand(records: list[dict[str, Any]], seat: int) -> dict[str, Any]:
    """Review of `seat` in a stored hand. `step` is the replay frame the decision was made
    in (the action itself leads to frame step + 1)."""
    meta, actions = header(records)
    info = (meta.get("seats") or [None] * 4)[seat] or {}
    logged = {} if info.get("is_bot") else {ev["seq"]: ev for ev in records[1:]}
    s = start_state(meta)
    decisions: list[dict[str, Any]] = []
    automatic = 0
    for step, (player, aid) in enumerate(actions):
        action = decode_action(aid)
        if player == seat and len(get_legal_actions(s, seat)) > 1:
            if _automatic(logged, len(s.events), seat, encode_action(action)):
                automatic += 1
            elif (d := judge_decision(s, seat, action)) is not None:
                decisions.append({"step": step, "turn": s.n_discards[seat] + 1, **d})
        s, _ = apply_action(s, player, action)
    costly = sorted((d for d in decisions if d["verdict"] != "best"),
                    key=lambda d: (-d["cost"], d["step"]))
    return {
        "seat": seat, "decisions": decisions, "automatic": automatic,
        "accuracy": round(100 * sum(max(0.0, 1 - d["cost"] / NO_CREDIT) for d in decisions)
                          / len(decisions), 1)
        if decisions else None,
        "counts": {v: sum(d["verdict"] == v for d in decisions)
                   for v in ("best", "fine", "questionable")},
        "key_steps": [d["step"] for d in costly[:KEY_DECISIONS]],
    }
