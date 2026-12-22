"""Per-player results of finished hands (table `game_players`): profile statistics and the
match history.

One row per person and hand, written with the hand, so a player's numbers come from an index
instead of from reading every stored game. Rows of older hands are derived from `games`.
Practice positions have no rows: they start halfway through someone else's hand.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import sqlalchemy as sa
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from backend.models import Game, GamePlayer, Room, User
from engine.match import MAX_DEALER_STREAK, ranks
from engine.score import TAI_NAMES

FAVOURITES = 6


def _dealer(seats: list[Any]) -> int | None:
    """Seat of the dealer; hands stored before seats carried their wind do not tell."""
    return next((i for i, s in enumerate(seats) if s and s.get("seat_wind") == 0), None)


def _placements(game: dict[str, Any], rounds: int | None, first_dealer: int | None
                ) -> list[int] | None:
    """Final places if this hand ended its match (the rule of engine.match.finish_hand)."""
    r = game["result"] or {}
    dealer = _dealer(game["seats"])
    if rounds is None or dealer is None or first_dealer is None or not r.get("final_scores"):
        return None
    keeps = r.get("kind") == "DRAW" or r.get("winner") == dealer
    if keeps and game["dealer_streak"] < MAX_DEALER_STREAK:
        return None
    if (dealer + 1) % 4 != first_dealer or game["round_wind"] + 1 < rounds:
        return None
    return ranks(r["final_scores"])


def player_rows(game: dict[str, Any], *, rounds: int | None, first_dealer: int | None
                ) -> list[dict[str, Any]]:
    """`game_players` rows for the people in one stored hand (a mapping of `games`)."""
    r = game["result"] or {}
    places = _placements(game, rounds, first_dealer)
    items = r.get("tai_breakdown") or []
    tai = r.get("tai", sum(i["tai"] for i in items) + (r.get("dealer_tai") or 0))
    payments = r.get("payments") or [0] * 4
    out = []
    for i, s in enumerate(game["seats"] or []):
        if not s or s.get("is_bot") or not s.get("user_id"):
            continue
        won = r.get("kind") == "HU" and r.get("winner") == i
        out.append({
            "game_id": game["id"], "seat": i, "user_id": s["user_id"],
            "match_id": game["room_id"] or game["id"], "created_at": game["created_at"],
            "taken_over": bool(s.get("taken_over")),
            "won": won, "self_draw": won and bool(r.get("self_draw")),
            # losing a flower to 七搶一 is no deal-in: nothing was discarded
            "dealt_in": r.get("kind") == "HU" and r.get("loser") == i and not r.get("flower_win"),
            "tai": tai if won else 0, "score_change": payments[i],
            "tai_types": [t["id"] for t in items] if won else [],
            "placement": places[i] if places else None,
        })
    return out


def record(db: Session, game: Game) -> None:
    """Add the player rows of a hand that is being saved."""
    people = [s["user_id"] for s in game.seats if s and s.get("user_id") and not s.get("is_bot")]
    if not people:
        return
    room = db.get(Room, game.room_id) if game.room_id else None
    first = game if game.dealer_seq == 0 else db.scalars(select(Game).where(
        Game.room_id == game.room_id, Game.dealer_seq == 0).limit(1)).first()
    fields = {k: getattr(game, k) for k in ("id", "room_id", "created_at", "round_wind",
                                           "dealer_streak", "seats", "result")}
    known = set(db.scalars(select(User.id).where(User.id.in_(people))))
    for row in player_rows(fields, rounds=(room.config or {}).get("rounds") if room else None,
                           first_dealer=_dealer(first.seats) if first else None):
        if row["user_id"] in known:
            db.add(GamePlayer(**row))


def backfill(conn: sa.Connection) -> int:
    """Rows for every hand stored before the table existed. Also run by the migration, so it
    names the columns itself instead of using models that may change later."""
    games = sa.table("games", *(sa.column(c) for c in (
        "id", "room_id", "round_wind", "dealer_seq", "dealer_streak")),
        sa.column("created_at", sa.DateTime()), sa.column("seats", sa.JSON()),
        sa.column("result", sa.JSON()))
    rooms = sa.table("rooms", sa.column("id"), sa.column("config", sa.JSON()))
    users = sa.table("users", sa.column("id"))
    target = sa.table("game_players", *(sa.column(c) for c in (
        "game_id", "seat", "user_id", "match_id", "taken_over", "won", "self_draw",
        "dealt_in", "tai", "score_change", "placement")),
        sa.column("created_at", sa.DateTime()), sa.column("tai_types", sa.JSON()))
    known = set(conn.scalars(select(users.c.id)))
    configs = {r.id: r for r in conn.execute(select(rooms))}
    first: dict[str, int | None] = {}
    added, last = 0, None
    while True:  # in pages: a server-side cursor cannot stay open while rows are inserted
        query = select(games).order_by(games.c.created_at, games.c.id).limit(500)
        if last is not None:
            query = query.where(sa.tuple_(games.c.created_at, games.c.id) > sa.tuple_(
                sa.literal(last[0], sa.DateTime()), sa.literal(last[1])))
        page = [dict(r._mapping) for r in conn.execute(query)]
        if not page:
            return added
        rows: list[dict[str, Any]] = []
        for g in page:
            if g["dealer_seq"] == 0 and g["room_id"]:
                first.setdefault(g["room_id"], _dealer(g["seats"] or []))
            if not any(s and s.get("user_id") in known for s in g["seats"] or []):
                continue
            room = configs.get(g["room_id"])
            rows += [r for r in player_rows(
                g, rounds=(room.config or {}).get("rounds") if room else None,
                first_dealer=first.get(g["room_id"])) if r["user_id"] in known]
        if rows:
            conn.execute(sa.insert(target), rows)
            added += len(rows)
        last = (page[-1]["created_at"], page[-1]["id"])


# ------------------------------------------------------------------ profile


def _share(n: int, of: int) -> float | None:
    return n / of if of else None


def stats(db: Session, user_id: str) -> dict[str, Any]:
    """Results over every hand the player finished themselves, not those a bot was finishing
    for them."""
    P = GamePlayer
    mine = (P.user_id == user_id, P.taken_over.is_(False))

    def count(col: Any) -> Any:
        return func.coalesce(func.sum(case((col, 1), else_=0)), 0)

    hands, wins, self_draws, deal_ins, tai = db.execute(select(
        func.count(), count(P.won), count(P.self_draw), count(P.dealt_in),
        func.coalesce(func.sum(P.tai), 0)).where(*mine)).one()
    places = {int(p): int(n) for p, n in db.execute(
        select(P.placement, func.count()).where(*mine, P.placement.is_not(None))
        .group_by(P.placement)) if p is not None}
    kinds = Counter(t for ids in db.scalars(select(P.tai_types).where(*mine, P.won.is_(True)))
                    for t in ids)
    matches = sum(places.values())
    return {
        "hands": hands, "wins": wins, "self_draws": self_draws, "deal_ins": deal_ins,
        "win_rate": _share(wins, hands), "self_draw_share": _share(self_draws, wins),
        "deal_in_rate": _share(deal_ins, hands), "avg_tai": _share(tai, wins),
        "matches": matches, "placements": [places.get(k, 0) for k in range(1, 5)],
        "avg_placement": _share(sum(k * n for k, n in places.items()), matches),
        "tai_types": [{"id": t, "name": TAI_NAMES.get(t, t), "count": n}
                      for t, n in kinds.most_common(FAVOURITES)],
    }


def _hand(row: GamePlayer, g: Game) -> dict[str, Any]:
    r = g.result or {}
    outcome = "draw" if r.get("kind") == "DRAW" else "self_draw" if row.self_draw \
        else "win" if row.won else "deal_in" if row.dealt_in else "other"
    return {"game_id": g.id, "seat": row.seat, "round_wind": g.round_wind,
            "hand_index": g.dealer_seq, "dealer_streak": g.dealer_streak, "outcome": outcome,
            # what the winner's hand was worth, whoever that was
            "tai": r.get("tai", 0) if r.get("kind") == "HU" else None,
            "score_change": row.score_change, "taken_over": row.taken_over,
            "created_at": g.created_at.isoformat()}


def matches(db: Session, user_id: str, page: int, limit: int) -> dict[str, Any]:
    """The player's matches, latest first, each with its hands in playing order."""
    P = GamePlayer
    total = db.scalar(select(func.count(sa.distinct(P.match_id))).where(P.user_id == user_id)) or 0
    keys = db.scalars(
        select(P.match_id).where(P.user_id == user_id).group_by(P.match_id)
        .order_by(func.max(P.created_at).desc(), P.match_id)
        .offset((page - 1) * limit).limit(limit)).all()
    grouped: dict[str, list[tuple[GamePlayer, Game]]] = {k: [] for k in keys}
    for row, g in db.execute(select(P, Game).join(Game, Game.id == P.game_id)
                             .where(P.user_id == user_id, P.match_id.in_(grouped))
                             .order_by(Game.dealer_seq, Game.created_at)):
        grouped[row.match_id].append((row, g))
    out = []
    for key, hands in grouped.items():
        row, last = hands[-1]
        scores = (last.result or {}).get("final_scores")
        out.append({
            "match_id": key, "created_at": last.created_at.isoformat(), "seat": row.seat,
            "opponents": [s["name"] if s else "" for i, s in enumerate(last.seats)
                          if i != row.seat],
            # None: the table broke up before the last hand (or an old hand that cannot tell)
            "placement": row.placement,
            "score": scores[row.seat] if scores else sum(r.score_change for r, _ in hands),
            "hands": [_hand(r, g) for r, g in hands],
        })
    return {"total": total, "page": page, "pages": -(-total // limit), "matches": out}
