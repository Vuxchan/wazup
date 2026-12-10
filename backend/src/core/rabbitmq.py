import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable

import aio_pika
from socketio.async_pubsub_manager import AsyncPubSubManager

logger = logging.getLogger(__name__)

RETRY_SECONDS = 2
OUTBOX_SIZE = 1000
HEARTBEAT_SECONDS = 10
# An instance that died without saying goodbye is forgotten after this long
PRESENCE_TTL_SECONDS = 30


class RabbitMQManager(AsyncPubSubManager):
    """Share Socket.IO events and online users between backend instances.

    Every instance has its own queue bound to one fanout exchange, so each event
    reaches all of them. A broker outage only stops the traffic between instances:
    python-socketio's own AsyncAioPikaManager lets it fail or block the request
    that emits, so publishing goes through an in-memory outbox instead.
    """

    name = "rabbitmq"

    def __init__(
        self,
        url: str,
        get_local_users: Callable[[], set[str]],
        on_remote_change: Callable[[], Awaitable[None]],
    ):
        super().__init__(channel="socketio")
        self.url = url
        self.get_local_users = get_local_users
        self.on_remote_change = on_remote_change
        self._outbox: asyncio.Queue[dict] = asyncio.Queue(OUTBOX_SIZE)
        self._publisher: asyncio.Task | None = None
        self._presence: dict[str, tuple[float, set[str]]] = {}  # instance -> (expiry, users)

    def initialize(self):
        super().initialize()
        self.server.start_background_task(self._heartbeat)

    # --- online users ---

    def remote_users(self) -> set[str]:
        return set().union(*(users for _, users in self._presence.values()))

    async def publish_presence(self, ask_others: bool = False) -> None:
        await self._publish({
            "method": "presence",
            "host_id": self.host_id,
            "users": sorted(self.get_local_users()),
            "ask_others": ask_others,
        })

    async def _heartbeat(self):
        while True:
            await asyncio.sleep(HEARTBEAT_SECONDS)
            before = self.remote_users()
            now = time.monotonic()
            self._presence = {host: p for host, p in self._presence.items() if p[0] > now}
            if self.remote_users() != before:
                await self.on_remote_change()
            await self.publish_presence()

    async def _receive_presence(self, data: dict) -> None:
        if data["host_id"] == self.host_id:
            return
        before = self.remote_users()
        self._presence[data["host_id"]] = (time.monotonic() + PRESENCE_TTL_SECONDS, set(data["users"]))
        if data["ask_others"]:
            await self.publish_presence()
        if self.remote_users() != before:
            await self.on_remote_change()

    # --- transport ---

    async def _exchange(self, connection):
        channel = await connection.channel()
        return channel, await channel.declare_exchange(self.channel, aio_pika.ExchangeType.FANOUT)

    async def _wait_before_retry(self, action: str, error: Exception) -> None:
        if asyncio.current_task().cancelling():
            # Shutting down: aio-pika replaced the CancelledError with its own error,
            # and retrying would keep the process alive until it is killed
            raise asyncio.CancelledError
        logger.warning("Cannot %s RabbitMQ, retrying: %r", action, error)
        await asyncio.sleep(RETRY_SECONDS)

    async def _publish(self, data: dict) -> None:
        if self._publisher is None:
            self._publisher = asyncio.create_task(self._publish_outbox())
        try:
            self._outbox.put_nowait(data)
        except asyncio.QueueFull:
            logger.warning("Outbox full, event not sent to the other instances")

    async def _publish_outbox(self):
        data = None
        reconnecting = False
        while True:
            try:
                async with await aio_pika.connect(self.url) as connection:
                    _, exchange = await self._exchange(connection)
                    if reconnecting:
                        # A fanout exchange drops events nobody listens to yet: let
                        # the other instances reconnect before flushing the outbox
                        await asyncio.sleep(2 * RETRY_SECONDS)
                        reconnecting = False
                    while True:
                        if data is None:
                            data = await self._outbox.get()
                        await exchange.publish(aio_pika.Message(json.dumps(data).encode()), routing_key="")
                        data = None
            except Exception as error:
                reconnecting = True
                await self._wait_before_retry("publish to", error)

    async def _listen(self):
        while True:
            try:
                async with await aio_pika.connect(self.url) as connection:
                    channel, exchange = await self._exchange(connection)
                    queue = await channel.declare_queue(exclusive=True)
                    await queue.bind(exchange)
                    logger.info("Listening to RabbitMQ")
                    await self.publish_presence(ask_others=True)
                    async for message in queue.iterator(no_ack=True):
                        data = json.loads(message.body)
                        if data["method"] == "presence":
                            await self._receive_presence(data)
                        else:
                            yield data
            except Exception as error:
                await self._wait_before_retry("receive from", error)
