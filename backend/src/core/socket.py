import logging
import socketio
from prometheus_client import Counter, Gauge
from src.api.deps import get_session, get_current_user
from src import crud
from src.schemas import NewMessageUpdate, ReadMessageUpdate, ConversationPublic, MessagePublic
from uuid import UUID

sio = socketio.AsyncServer(
    async_mode='asgi',
    cors_allowed_origins=[]
)

sio_app = socketio.ASGIApp(
    socketio_server=sio,
    socketio_path="socket.io"
)

user_to_sids = {}
sid_to_user = {}

logger = logging.getLogger(__name__)

CONNECTED_CLIENTS = Gauge("socketio_connected_clients", "Socket.IO clients connected to this instance")
CONNECTED_CLIENTS.set_function(lambda: len(sid_to_user))
EVENTS_EMITTED = Counter("socketio_events_emitted_total", "Chat events emitted", ["event"])

async def emit_to_room(event: str, data: dict, room: str) -> None:
    await sio.emit(event, data, room)
    EVENTS_EMITTED.labels(event).inc()

@sio.event
async def connect(sid, environ, auth) -> None:
    token = auth.get('token')
    session = next(get_session())
    user = get_current_user(session, token)

    logger.info('Socket connected', extra={'fields': {'sid': sid, 'user_id': user.id}})

    user_id = user.id
    sid_to_user[sid] = user_id

    if user_id not in user_to_sids:
        user_to_sids[user_id] = set()

    user_to_sids[user_id].add(sid)

    online_users = [str(uid) for uid in user_to_sids.keys()]
    await sio.emit("online_users", online_users)

    conversation_ids = crud.get_conversation_ids(session, user_id)
    for cid in conversation_ids:
        await sio.enter_room(sid, cid)

    await sio.enter_room(sid, str(user_id))

@sio.event
async def disconnect(sid) -> None:
    user_id = sid_to_user[sid]

    if user_id:
        user_to_sids[user_id].discard(sid)

        if not user_to_sids[user_id]:
            del user_to_sids[user_id]

        del sid_to_user[sid]

    online_users = [str(uid) for uid in user_to_sids.keys()]
    await sio.emit("online_users", online_users)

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
    await sio.enter_room(sid, conversation_id)