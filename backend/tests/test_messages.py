import pytest
from sqlmodel import Session

from src import crud
from src.core.db import engine


@pytest.fixture
def group(new_user):
    """(owner, member, conversation id) of a three-person group."""
    owner, *members = (new_user() for _ in range(3))
    for member in members:
        owner.post("/api/v1/friends/requests", json={"to": member.user_id, "requestMessage": "hi"})
        request_id = member.get("/api/v1/friends/requests").json()["received"][0]["id"]
        assert member.post(f"/api/v1/friends/requests/{request_id}/accept").status_code == 200
    created = owner.post("/api/v1/conversations", json={
        "type": "group", "name": "team", "memberIds": [m.user_id for m in members],
    })
    assert created.status_code == 201
    return owner, members[0], created.json()["id"]


def test_group_text_message(group):
    owner, member, conversation_id = group
    sent = owner.post("/api/v1/messages/group", json={"conversationId": conversation_id, "content": "hello"})
    assert sent.status_code == 201

    messages = member.get(f"/api/v1/conversations/{conversation_id}/messages").json()["messages"]
    assert [m["content"] for m in messages] == ["hello"]


def test_image_url_comes_from_the_server(group):
    owner, member, conversation_id = group
    with Session(engine) as session:
        image_id = str(crud.create_file(session, "https://img.example/real.png", "public-id", owner.user_id).id)
    body = {"conversationId": conversation_id, "image": {"id": image_id, "url": "javascript:alert(1)"}}

    sent = owner.post("/api/v1/messages/group", json=body)
    assert sent.status_code == 201
    assert sent.json()["imgUrl"] == "https://img.example/real.png"

    # Someone else's image
    assert member.post("/api/v1/messages/group", json=body).status_code == 403
