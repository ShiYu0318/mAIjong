"""Turn clock: relative seconds in every request, and who may extend the time."""

from __future__ import annotations

import asyncio
import time

from backend.ws.hub import Room, RoomConfig, RoomManager
from engine.actions import ActionType
from engine.game import Phase, acting_players, get_legal_actions
from tests.backend.test_result_resync import Sock


async def table(bots: list[int | None], **cfg) -> tuple[Room, dict[int, Sock]]:
    config = RoomConfig(**{"time_limit": 30, "bot_delay": 0, "bot_levels": bots, **cfg})
    room = RoomManager().create("r", "PRIVATE", config, None)
    socks: dict[int, Sock] = {}
    for i in range(4):
        if bots[i] is None:
            seat = room.join(None, f"P{i}")
            socks[seat] = Sock()
            await room.connect(seat, socks[seat], room.nonce(seat))
    await room.start()
    return room, socks


def requests(s: Sock) -> list[dict]:
    return [m["payload"] for m in s.got if m["type"] == "ACTION_REQUEST"]


async def discard_until(room: Room, wanted: int) -> None:
    """Play on until `wanted` people have to answer the same discard."""
    for _ in range(2000):
        g = room.game
        assert g is not None and g.phase is not Phase.ENDED
        actors = acting_players(g)
        if len(actors) >= wanted:
            return
        legal = get_legal_actions(g, actors[0])
        pick = next((a for a in legal if a.type is ActionType.PASS), None) \
            or next(a for a in legal if a.type is ActionType.DISCARD)
        async with room.lock:
            await room._apply(actors[0], pick)
    raise AssertionError("nobody ever shared a clock")


def test_requests_say_how_many_seconds_are_left():
    async def run() -> None:
        room, socks = await table([None] * 4)
        seat = acting_players(room.game)[0]
        first = requests(socks[seat])[-1]
        assert 29 < first["remaining"] <= 30
        assert abs(first["deadline"] - time.time() - first["remaining"]) < 1
        room.deadline -= 12  # later: a resync sends what is left now
        await room.handle(seat, {"type": "READY"})
        assert 17 < requests(socks[seat])[-1]["remaining"] <= 18
        await room.close()

        room, socks = await table([None] * 4, time_limit=None)
        assert requests(socks[acting_players(room.game)[0]])[-1]["remaining"] is None
        await room.close()

    asyncio.run(run())


def test_only_someone_who_has_to_act_can_extend():
    async def run() -> None:
        room, socks = await table([None] * 4)
        seat = acting_players(room.game)[0]
        other = (seat + 1) % 4
        before = room.deadline
        await room.handle(other, {"type": "EXTEND_TIME"})
        assert room.deadline == before and not room.seats[other].extension_used
        await room.handle(seat, {"type": "EXTEND_TIME"})
        assert room.deadline == before + 15
        assert requests(socks[seat])[-1]["remaining"] > 40
        await room.handle(seat, {"type": "EXTEND_TIME"})  # once per match
        assert room.deadline == before + 15
        await room.close()

    asyncio.run(run())


def test_everyone_on_the_same_clock_hears_of_the_extension():
    async def run() -> None:
        for seed in range(40):  # some deals never have two people answer one discard
            room, socks = await table([None] * 4)
            room.rng.seed(seed)
            try:
                await discard_until(room, 2)
                break
            except AssertionError:
                await room.close()
        a, b = acting_players(room.game)[:2]
        seen = len(requests(socks[b]))
        await room.handle(a, {"type": "EXTEND_TIME"})
        assert len(requests(socks[b])) == seen + 1
        assert requests(socks[b])[-1]["remaining"] > 40
        assert requests(socks[b])[-1]["deadline"] == requests(socks[a])[-1]["deadline"]
        await room.close()

    asyncio.run(run())


def test_extending_moves_the_timeout_and_schedules_no_bot_twice():
    async def run() -> None:
        room, socks = await table([None] * 4, time_limit=1)
        seat = acting_players(room.game)[0]
        version, tasks = room.version, len(room.tasks)
        await room.handle(seat, {"type": "EXTEND_TIME"})
        assert len(room.tasks) == tasks + 1  # the new clock, nothing else
        await asyncio.sleep(1.3)
        assert room.version == version  # the old clock ran out without playing for us
        assert "ERROR" not in socks[seat].kinds()
        await room.close()

    asyncio.run(run())
