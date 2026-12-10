import asyncio
import os
import time

import pytest
import socketio

from src.core import rabbitmq
from src.core.rabbitmq import RabbitMQManager

URL = os.getenv("TEST_RABBITMQ_URL", "amqp://guest:guest@localhost:5673/")


@pytest.fixture(autouse=True)
def fast_timers(monkeypatch):
    monkeypatch.setattr(rabbitmq, "HEARTBEAT_SECONDS", 0.2)
    monkeypatch.setattr(rabbitmq, "RETRY_SECONDS", 0.1)


class Instance:
    """A backend instance reduced to its Socket.IO server."""

    def __init__(self, *users, url=URL):
        self.users = set(users)
        self.changes = 0
        self.received = []

        async def on_remote_change():
            self.changes += 1

        self.manager = RabbitMQManager(url, lambda: self.users, on_remote_change)
        self.sio = socketio.AsyncServer(async_mode="asgi", client_manager=self.manager)
        self.manager.set_server(self.sio)

        async def record(message):
            self.received.append((message["event"], message["data"], message["room"]))

        self.manager._handle_emit = record
        self.manager.initialize()


async def until(condition, timeout=10):
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.02)


def test_event_reaches_the_other_instance_once():
    async def scenario():
        a, b = Instance("ann"), Instance("bob")
        await until(lambda: a.manager.remote_users() and b.manager.remote_users())
        await a.sio.emit("new_message", {"content": "hi"}, "room-1")
        await until(lambda: b.received)
        await asyncio.sleep(0.2)
        expected = [("new_message", [{"content": "hi"}], "room-1")]
        assert b.received == expected
        assert a.received == expected  # its own copy from the broker is ignored

    asyncio.run(scenario())


def test_online_users_are_shared():
    async def scenario():
        a, b = Instance("ann"), Instance("bob")
        await until(lambda: a.manager.remote_users() == {"bob"} and b.manager.remote_users() == {"ann"})
        b.users.clear()
        await b.manager.publish_presence()
        await until(lambda: a.manager.remote_users() == set())
        changes = a.changes
        await asyncio.sleep(0.6)
        assert a.changes == changes  # heartbeats without news stay silent

    asyncio.run(scenario())


def test_crashed_instance_is_forgotten(monkeypatch):
    monkeypatch.setattr(rabbitmq, "PRESENCE_TTL_SECONDS", 0.5)

    async def scenario():
        a = Instance("ann")
        await a.manager._receive_presence({"host_id": "crashed", "users": ["bob"], "ask_others": False})
        assert a.manager.remote_users() == {"bob"}
        await until(lambda: a.manager.remote_users() == set(), timeout=3)
        assert a.changes == 2

    asyncio.run(scenario())


def test_broker_outage_does_not_block_or_fail_emit(monkeypatch):
    monkeypatch.setattr(rabbitmq, "OUTBOX_SIZE", 5)

    async def scenario():
        a = Instance("ann", url="amqp://guest:guest@127.0.0.1:1/")
        start = time.monotonic()
        for i in range(20):  # more than the outbox holds
            await a.sio.emit("new_message", i, "room-1")
        assert time.monotonic() - start < 0.5
        assert len(a.received) == 20  # clients of this instance still get everything

    asyncio.run(scenario())
