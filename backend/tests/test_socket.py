import asyncio
from uuid import UUID

import pytest
import socketio

from src.core import socket
from src.core.db import engine


@pytest.fixture
def rooms(monkeypatch):
    joined = []

    async def enter_room(sid, room):
        joined.append(room)

    monkeypatch.setattr(socket.sio, "enter_room", enter_room)
    return joined


@pytest.mark.parametrize("auth", [None, {}, {"token": "invalid"}])
def test_connection_without_valid_token_is_refused(migrated_db, auth):
    with pytest.raises(socketio.exceptions.ConnectionRefusedError):
        asyncio.run(socket.connect("sid", {}, auth))
    assert "sid" not in socket.sid_to_user


def test_connection_releases_its_database_session(new_user, rooms):
    user = new_user()
    token = user.headers["Authorization"].removeprefix("Bearer ")
    asyncio.run(socket.connect("sid", {}, {"token": token}))
    try:
        assert socket.user_to_sids[user.user_id] == {"sid"}
        assert engine.pool.checkedout() == 0
    finally:
        asyncio.run(socket.disconnect("sid"))
    assert socket.user_to_sids == {} and socket.sid_to_user == {}


def test_only_members_can_join_a_conversation(new_user, rooms, monkeypatch):
    owner, friend, stranger = new_user(), new_user(), new_user()
    owner.post("/api/v1/friends/requests", json={"to": friend.user_id, "requestMessage": "hi"})
    request_id = friend.get("/api/v1/friends/requests").json()["received"][0]["id"]
    friend.post(f"/api/v1/friends/requests/{request_id}/accept")
    conversation_id = owner.post("/api/v1/conversations", json={
        "type": "direct", "name": None, "memberIds": [friend.user_id],
    }).json()["id"]
    monkeypatch.setattr(socket, "sid_to_user", {"friend": UUID(friend.user_id), "stranger": UUID(stranger.user_id)})

    asyncio.run(socket.join_conversation("stranger", conversation_id))
    assert rooms == []
    asyncio.run(socket.join_conversation("friend", conversation_id))
    assert rooms == [conversation_id]
