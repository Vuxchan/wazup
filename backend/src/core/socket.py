import logging
import socketio
from fastapi import HTTPException
from prometheus_client import Counter, Gauge
from sqlmodel import Session
from src.api.deps import get_current_user
from src import crud
from src.core.config import settings
from src.core.db import engine
from src.core.rabbitmq import RabbitMQManager
from src.schemas import NewMessageUpdate, ReadMessageUpdate, ConversationPublic, MessagePublic
from uuid import UUID

logger = logging.getLogger(__name__)

# Clients connected to this instance
user_to_sids: dict[str, set[str]] = {}
sid_to_user: dict[str, UUID] = {}

async def send_online_users() -> None:
    online_users = set(user_to_sids)
    if rabbitmq:
        online_users |= rabbitmq.remote_users()
    # ignore_queue: only to the clients of this instance, the others send their own list
    await sio.emit("online_users", sorted(online_users), ignore_queue=True)

async def local_users_changed() -> None:
    await send_online_users()
    if rabbitmq:
        await rabbitmq.publish_presence()

# Without RABBITMQ_URL everything stays in memory: fine for a single instance only
rabbitmq = RabbitMQManager(
    settings.RABBITMQ_URL,
    get_local_users=lambda: set(user_to_sids),
    on_remote_change=send_online_users
) if settings.RABBITMQ_URL else None

sio = socketio.AsyncServer(
    async_mode='asgi',
    cors_allowed_origins=[],
    client_manager=rabbitmq
)

sio_app = socketio.ASGIApp(
    socketio_server=sio,
    socketio_path="socket.io"
)

CONNECTED_CLIENTS = Gauge("socketio_connected_clients", "Socket.IO clients connected to this instance")
CONNECTED_CLIENTS.set_function(lambda: len(sid_to_user))
EVENTS_EMITTED = Counter("socketio_events_emitted_total", "Chat events emitted", ["event"])

async def emit_to_room(event: str, data: dict, room: str) -> None:
    await sio.emit(event, data, room)
    EVENTS_EMITTED.labels(event).inc()

@sio.event
async def connect(sid, environ, auth) -> None:
    try:
        with Session(engine) as session:
            user_id = get_current_user(session, (auth or {}).get('token')).id
            conversation_ids = crud.get_conversation_ids(session, user_id)
    except HTTPException as error:
        raise socketio.exceptions.ConnectionRefusedError(error.detail)

    sid_to_user[sid] = user_id
    user_to_sids.setdefault(str(user_id), set()).add(sid)

    for room in [str(user_id), *conversation_ids]:
        await sio.enter_room(sid, room)

    await local_users_changed()

    logger.info('Socket connected', extra={'fields': {'sid': sid, 'user_id': user_id}})

@sio.event
async def disconnect(sid) -> None:
    user_id = sid_to_user.pop(sid, None)
    if not user_id:
        return

    sids = user_to_sids[str(user_id)]
    sids.discard(sid)
    if not sids:
        del user_to_sids[str(user_id)]

    await local_users_changed()

    logger.info('Socket disconnected', extra={'fields': {'sid': sid, 'user_id': user_id}})

async def emit_new_message(conversation_update: NewMessageUpdate, message: MessagePublic):
    data = { 
        "conversation": conversation_update.model_dump(mode="json", by_alias=True), 
        "message": message.model_dump(mode="json", by_alias=True)
    }
    await emit_to_room("new_message", data, str(conversation_update.id))

async def emit_new_direct(conversation: ConversationPublic, user_id: UUID):
    data = conversation.model_dump(mode="json", by_alias=True)
    await emit_to_room("new_direct", data, str(user_id))

async def emit_read_message(conversation_update: ReadMessageUpdate):
    data = conversation_update.model_dump(mode="json", by_alias=True)
    await emit_to_room("read_message", {"conversation": data}, str(conversation_update.id))

async def emit_new_group(conversation: ConversationPublic, user_id: UUID):
    data = conversation.model_dump(mode="json", by_alias=True)
    await emit_to_room("new_group", data, str(user_id))

@sio.on("join_conversation")
async def join_conversation(sid, conversation_id):
    with Session(engine) as session:
        conversation_ids = crud.get_conversation_ids(session, sid_to_user[sid])
    # Members only: anyone in the room receives its messages
    if conversation_id in conversation_ids:
        await sio.enter_room(sid, conversation_id)
