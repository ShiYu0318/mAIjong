"""WebSocket endpoint: ws://host/ws/game/{room_id}?token={ws_token}[&batch=1]

Without a token the connection joins as a spectator (no concealed tiles).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.metrics import METRICS
from backend.security import TokenError, decode_token
from backend.security_middleware import TokenBucket, _limit
from backend.ws.batching import BatchingSocket
from backend.ws.hub import RoomManager

router = APIRouter()


async def _relay_spectator(ws: WebSocket, manager: RoomManager, room_id: str,
                           snap: dict[str, Any]) -> None:
    """Watch a room owned by another instance through the Redis channel."""
    await ws.accept()
    await ws.send_json({"type": "ROOM_STATE", "payload": snap.get("public", {})})
    view = await manager.store.get_view(room_id)
    if view is not None:
        await ws.send_json({"type": "STATE_UPDATE", "payload": view})

    async def forward() -> None:
        async for msg in manager.store.subscribe(room_id):
            await ws.send_json(msg)

    relay = asyncio.create_task(forward())
    METRICS.ws_connected()
    try:
        while True:  # spectators only send pings; any receive error means they left
            await ws.receive_text()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        METRICS.ws_disconnected()
        relay.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await relay


async def _refuse(ws: WebSocket, code: int, reason: str | None = None) -> None:
    """Close with a code the browser can read: closing before the handshake is accepted
    reaches it as a plain network error, and the page would retry forever."""
    await ws.accept()
    await ws.close(code=code, reason=reason)


@router.websocket("/ws/game/{room_id}")
async def game_socket(ws: WebSocket, room_id: str, token: str | None = None,
                      batch: int = 0) -> None:
    manager: RoomManager = ws.app.state.rooms
    room = manager.get(room_id)
    seat: int | None = None
    nonce = ""
    if token:
        try:
            claims = decode_token(token, "ws")
        except TokenError:
            await _refuse(ws, 4401)
            return
        if claims.get("room") != room_id:
            await _refuse(ws, 4403)
            return
        seat, nonce = int(claims["seat"]), str(claims.get("nonce", ""))
    if room is None:
        snap = await manager.store.load(room_id)
        if snap is None:
            await _refuse(ws, 4404)
            return
        if seat is not None:  # seated play happens on the instance that owns the room
            await _refuse(ws, 4409, f"room is hosted by {snap.get('owner')}")
            return
        if snap.get("kind") == "PRACTICE":  # as Room.watchable
            await _refuse(ws, 4403)
            return
        await _relay_spectator(ws, manager, room_id, snap)
        return
    await ws.accept()
    METRICS.ws_connected()
    sock: Any = BatchingSocket(ws) if batch else ws
    # refused: the holder of this token left the seat, or the table cannot be watched
    if not await room.connect(seat, sock, nonce):
        METRICS.ws_disconnected()
        await ws.close(code=4403)
        return
    bucket = TokenBucket(_limit("RATE_LIMIT_WS_PER_SEC", "20"), 1)  # per socket
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg: Any = json.loads(raw)
            except ValueError:  # a broken message must not cost the player their seat
                await sock.send_json({"type": "ERROR", "payload": {
                    "code": "BAD_MESSAGE", "message": "訊息格式錯誤"}})
                continue
            if seat is None or not isinstance(msg, dict):
                continue
            if not room.holds(seat, sock):  # left the seat; someone else may sit there now
                break
            if not bucket.allow("ws"):
                await sock.send_json({"type": "ERROR", "payload": {
                    "code": "RATE_LIMIT", "message": "訊息太頻繁，請稍候"}})
                if msg.get("type") == "ACTION":
                    # the dropped move cleared the client's buttons: send the request again
                    # so the hand cannot stall waiting for a move that never arrives
                    await room.handle(seat, {"type": "READY"})
                continue
            await room.handle(seat, msg)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        METRICS.ws_disconnected()
        with contextlib.suppress(Exception):
            await room.disconnect(seat, sock)
