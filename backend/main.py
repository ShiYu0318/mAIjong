"""FastAPI application factory.

Run locally:  uv run uvicorn backend.main:app --reload
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from backend.config import Settings, get_settings
from backend.db import init_db, session_factory
from backend.metrics import render as render_metrics
from backend.models import Room as RoomRow
from backend.observability import init_sentry, redact_tokens_in_server_logs
from backend.persistence import save_hand
from backend.replay_check import verify_game
from backend.routers import (
    agents,
    auth,
    competition,
    games,
    lab,
    practice,
    profile,
    rooms,
    tutor,
)
from backend.security_middleware import SecurityMiddleware
from backend.ws import game_ws
from backend.ws.hub import Room, RoomManager
from backend.ws.store import store_from_settings
from engine.game import GameState

API_PREFIX = "/api/v1"


def _seat_rows(db: Any, g: GameState, seats: list[Any]) -> list[Any]:
    """games.seats (SPEC 08): add each seat's wind and its rating when the hand started."""
    from backend.models import Agent, User

    out: list[Any] = []
    for i, st in enumerate(seats):
        if st is None:
            out.append(None)
            continue
        elo = None
        if st.get("agent_id"):
            row = db.get(Agent, st["agent_id"])
            elo = row.elo if row else None
        elif st.get("user_id") and not st.get("is_bot"):
            user = db.get(User, st["user_id"])
            elo = user.elo_human if user else None
        out.append({**st, "seat_wind": g.seat_wind(i), "initial_elo": elo})
    return out


def _save_hand(room: Room, g: GameState, hand_index: int, seats: list[Any],
               decisions: dict[int, dict[str, Any]], actions: list[list[int]]) -> None:
    duration = time.time() - room.hand_started_at if room.hand_started_at else None
    with session_factory()() as db:
        seats = _seat_rows(db, g, seats)
        if db.get(RoomRow, room.id) is None:  # quick-match / arena rooms live only in memory
            db.add(RoomRow(id=room.id, code=room.code, type=room.kind,
                           config=room.public()["config"], created_by=room.host_id))
            db.flush()
        game = save_hand(db, g, room_id=room.id, hand_index=hand_index, seats=seats,
                         decisions=decisions, actions=actions, is_public=room.config.public,
                         scenario=room.scenario, duration_s=duration)
        # already off the event loop (asyncio.to_thread): re-run the hand right away
        verify_game(db, game)


def _progress(room: Room, g: GameState, final_scores: list[int] | None
              ) -> dict[int, list[dict[str, Any]]]:
    """Level/mission/achievement updates for every seated account (docs design §8)."""
    from backend import progression
    from backend.models import User
    from engine.match import ranks

    out: dict[int, list[dict[str, Any]]] = {}
    if g.result is None or room.scenario is not None:
        return out
    order = ranks(final_scores) if final_scores is not None else None
    with session_factory()() as db:
        for st in room.seats:
            if st is None or st.user_id is None or st.is_bot:
                continue
            user = db.get(User, st.user_id)
            if user is None:
                continue
            events = progression.record_hand(db, user, st.index, g.result,
                                             bool(g.declared_ting[st.index]))
            if order is not None:
                events += progression.record_match(db, user, order[st.index])
            p = progression.get_progress(db, user)
            out[st.index] = [*events, {"type": "STATE", "level": p.level, "xp": p.xp,
                                       "xp_next": progression.xp_for_next(p.level),
                                       "coins": p.coins}]
        db.commit()
    return out


async def _arena_loop(interval: float) -> None:
    """Play a rated arena match every `interval` seconds (P10-1). With Celery configured,
    the beat schedule in backend.tasks.training_tasks does this instead."""
    from backend.tasks.training_tasks import run_one_arena_match

    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(run_one_arena_match)
        except Exception:
            logging.getLogger("maijong.arena").exception("arena match failed")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    from backend.routers.competition import current_season

    with session_factory()() as db:
        current_season(db)  # rankings count from the start of the active season
    app.state.rooms = RoomManager(save_hook=_save_hand, store=store_from_settings(),
                                  progress_hook=_progress)
    restored = await app.state.rooms.restore()
    if restored:
        logging.getLogger("maijong").info("restored %d rooms from Redis", restored)
    interval = float(os.environ.get("ARENA_INTERVAL", "0"))
    in_process = interval > 0 and not os.environ.get("CELERY_BROKER_URL")
    arena = asyncio.create_task(_arena_loop(interval)) if in_process else None
    sweeper = asyncio.create_task(app.state.rooms.sweep_forever())
    yield
    sweeper.cancel()
    if arena is not None:
        arena.cancel()
    await app.state.rooms.shutdown()


def create_app() -> FastAPI:
    init_sentry()
    redact_tokens_in_server_logs()
    settings = get_settings()
    if settings.secret_key == Settings().secret_key and not settings.debug and \
            settings.database_url.startswith("postgresql"):
        logging.getLogger("maijong").warning("SECRET_KEY is the development default; set one")
    app = FastAPI(title="mAIjong", version="0.1.0", lifespan=lifespan)
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(rooms.router, prefix=API_PREFIX)
    app.include_router(tutor.router, prefix=API_PREFIX)
    app.include_router(games.router, prefix=API_PREFIX)
    app.include_router(lab.router, prefix=API_PREFIX)
    app.include_router(agents.router, prefix=API_PREFIX)
    app.include_router(competition.router, prefix=API_PREFIX)
    app.include_router(practice.router, prefix=API_PREFIX)
    app.include_router(profile.router, prefix=API_PREFIX)
    app.include_router(game_ws.router)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request) -> PlainTextResponse:
        token = os.environ.get("METRICS_TOKEN")
        if token and not hmac.compare_digest(request.headers.get("authorization", ""),
                                             f"Bearer {token}"):
            return PlainTextResponse("unauthorized\n", status_code=401)
        return PlainTextResponse(render_metrics(app.state.rooms),
                                 media_type="text/plain; version=0.0.4")

    return app


app = create_app()
