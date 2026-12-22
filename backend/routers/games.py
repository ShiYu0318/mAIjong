"""Finished games, replays and annotations (SPEC 04.8, 09.1).

Replays are capability links: anyone with the game id can watch it. The public flag
only controls listing in the replay explorer.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.deps import OptionalUserDep, PageParam, SessionDep, UserDep
from backend.models import Game, GamePlayer, ReplayAnnotation, User
from backend.persistence import read_replay
from backend.replay import ReplayError, build_frames
from backend.review import review_hand
from backend.security_middleware import clean_text
from backend.storage import get_storage

router = APIRouter(tags=["games"])


def _game(db: SessionDep, game_id: str) -> Game:
    g = db.get(Game, game_id)
    if g is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "game not found")
    return g


def game_out(g: Game) -> dict[str, Any]:
    return {
        "id": g.id, "room_id": g.room_id, "round_wind": g.round_wind,
        "hand_index": g.dealer_seq, "dealer_streak": g.dealer_streak, "seats": g.seats,
        "result": g.result, "is_public": g.is_public, "created_at": g.created_at.isoformat(),
    }


@router.get("/games/{game_id}")
def get_game(game_id: str, db: SessionDep) -> dict[str, Any]:
    return game_out(_game(db, game_id))


@router.get("/games/{game_id}/replay")
def replay_url(game_id: str, db: SessionDep, request: Request) -> dict[str, str]:
    """Download link: a presigned S3 URL when configured, else the API endpoint."""
    _game(db, game_id)
    url = get_storage().presigned_url(game_id) \
        or str(request.url_for("download_replay", game_id=game_id))
    return {"url": url}


@router.get("/games/{game_id}/replay/download", name="download_replay")
def download_replay(game_id: str, db: SessionDep) -> Response:
    _game(db, game_id)
    try:
        data = get_storage().get(game_id)
    except FileNotFoundError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "replay file missing") from e
    return Response(data, media_type="application/gzip", headers={
        "Content-Disposition": f'attachment; filename="{game_id}.jsonl.gz"'})


@router.get("/games/{game_id}/frames")
def frames(game_id: str, db: SessionDep) -> dict[str, Any]:
    g = _game(db, game_id)
    try:
        data = build_frames(read_replay(game_id))
    except (FileNotFoundError, ReplayError) as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"replay unavailable: {e}") from e
    data["game"] = game_out(g)
    return data


@lru_cache(maxsize=256)
def _review(game_id: str, seat: int) -> dict[str, Any]:
    """Stored hands never change, so neither does their review."""
    return review_hand(read_replay(game_id), seat)


@router.get("/games/{game_id}/review")
def review(game_id: str, db: SessionDep, seat: Annotated[int, Query(ge=0, le=3)]
           ) -> dict[str, Any]:
    """How one seat's moves compare with the AI's; open to whoever can open the replay."""
    _game(db, game_id)
    try:
        return _review(game_id, seat)
    except (FileNotFoundError, ReplayError) as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"replay unavailable: {e}") from e


@router.get("/users/{user_id}/games")
def user_games(user_id: str, db: SessionDep, viewer: OptionalUserDep, page: PageParam = 1,
               limit: int = 20) -> list[dict[str, Any]]:
    """A player's hands; the ones that are not public are listed for that player only."""
    own = viewer is not None and viewer.id == user_id
    limit = max(1, min(100, limit))
    query = select(Game).join(GamePlayer, GamePlayer.game_id == Game.id) \
        .where(GamePlayer.user_id == user_id).order_by(Game.created_at.desc(), Game.id)
    if not own:
        query = query.where(Game.is_public.is_(True))
    rows = db.scalars(query.offset((max(1, page) - 1) * limit).limit(limit))
    return [game_out(g) for g in rows]


class AnnotationIn(BaseModel):
    seq: int = Field(ge=0, le=100_000)
    note: str = Field(min_length=1, max_length=500)


@router.get("/games/{game_id}/annotations")
def list_annotations(game_id: str, db: SessionDep) -> list[dict[str, Any]]:
    _game(db, game_id)
    rows = db.scalars(select(ReplayAnnotation).where(ReplayAnnotation.game_id == game_id)
                      .order_by(ReplayAnnotation.seq)).all()
    names = {u.id: u.username for u in db.scalars(
        select(User).where(User.id.in_({r.user_id for r in rows}))).all()} if rows else {}
    return [{"id": r.id, "seq": r.seq, "note": r.note, "user": names.get(r.user_id, ""),
             "created_at": r.created_at.isoformat()} for r in rows]


@router.post("/games/{game_id}/annotations", status_code=status.HTTP_201_CREATED)
def add_annotation(game_id: str, body: AnnotationIn, db: SessionDep, user: UserDep
                   ) -> dict[str, Any]:
    _game(db, game_id)
    note = clean_text(body.note, 500)
    if not note:
        raise HTTPException(422, "note is empty")
    row = ReplayAnnotation(game_id=game_id, user_id=user.id, seq=body.seq, note=note)
    db.add(row)
    db.commit()
    return {"id": row.id, "seq": row.seq, "note": row.note, "user": user.username}
