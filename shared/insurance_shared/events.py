"""Event envelope and event buses (in-memory for dev/tests, RabbitMQ for deployment). See docs/event-flow.md."""

import json
import logging
import threading
import time
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Protocol

from insurance_shared.logging import correlation_id_var

logger = logging.getLogger(__name__)

EXCHANGE = "insurance.events"
DEAD_LETTER_EXCHANGE = "insurance.events.dlx"


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    raise TypeError(f"Unserialisable type {type(value).__name__}")


@dataclass(frozen=True)
class Event:
    event_type: str
    payload: dict[str, Any]
    producer: str
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    occurred_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    correlation_id: str = field(default_factory=lambda: correlation_id_var.get())
    version: int = 1

    @classmethod
    def create(cls, event_type: str, payload: dict[str, Any], producer: str) -> "Event":
        return cls(event_type=event_type, payload=payload, producer=producer)

    def to_json(self) -> str:
        return json.dumps(asdict(self), default=_json_default)

    @classmethod
    def from_json(cls, raw: str | bytes) -> "Event":
        data = json.loads(raw)
        return cls(**{k: data[k] for k in cls.__dataclass_fields__ if k in data})

    def normalized(self) -> "Event":
        """Round-trip through JSON so in-memory delivery sees exactly what RabbitMQ would deliver."""
        return Event.from_json(self.to_json())


Handler = Callable[[Event], None]


class EventBus(Protocol):
    def publish(self, event: Event) -> None: ...
    def subscribe(self, event_type: str, handler: Handler) -> None: ...
    def start(self) -> None: ...
    def stop(self) -> None: ...


class InMemoryEventBus:
    """Synchronous bus. Sharing one instance between several apps simulates the broker in integration tests."""

    def __init__(self) -> None:
        self.published: list[Event] = []
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def publish(self, event: Event) -> None:
        delivered = event.normalized()
        self.published.append(delivered)
        logger.info("event.published", extra={"event_type": event.event_type, "event_id": event.event_id})
        for handler in list(self._handlers.get(event.event_type, [])):
            _dispatch(handler, delivered)

    def subscribe(self, event_type: str, handler: Handler) -> None:
        self._handlers[event_type].append(handler)

    def of_type(self, event_type: str) -> list[Event]:
        return [e for e in self.published if e.event_type == event_type]

    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None


def _dispatch(handler: Handler, event: Event) -> None:
    token = correlation_id_var.set(event.correlation_id or "-")
    try:
        handler(event)
    finally:
        correlation_id_var.reset(token)


class RabbitMQEventBus:
    """Topic-exchange publisher plus a background consumer thread with reconnect/back-off."""

    def __init__(self, url: str, service_name: str) -> None:
        self.url = url
        self.queue = f"{service_name}.events"
        self._handlers: dict[str, list[Handler]] = defaultdict(list)
        self._publish_lock = threading.Lock()
        self._publish_conn: Any = None
        self._publish_channel: Any = None
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        self._consume_conn: Any = None

    # -- publishing -------------------------------------------------------------
    def _ensure_publisher(self) -> Any:
        import pika

        if self._publish_conn is None or self._publish_conn.is_closed:
            self._publish_conn = pika.BlockingConnection(pika.URLParameters(self.url))
            self._publish_channel = self._publish_conn.channel()
            self._publish_channel.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
            self._publish_channel.confirm_delivery()
        return self._publish_channel

    def publish(self, event: Event) -> None:
        import pika

        body = event.to_json().encode()
        props = pika.BasicProperties(
            content_type="application/json", delivery_mode=2, message_id=event.event_id,
            correlation_id=event.correlation_id, type=event.event_type,
        )
        with self._publish_lock:
            for attempt in (1, 2):
                try:
                    self._ensure_publisher().basic_publish(EXCHANGE, event.event_type, body, props)
                    logger.info("event.published", extra={"event_type": event.event_type, "event_id": event.event_id})
                    return
                except Exception:
                    self._publish_conn = None
                    if attempt == 2:
                        logger.exception("event.publish_failed", extra={"event_type": event.event_type})
                        raise

    # -- consuming --------------------------------------------------------------
    def subscribe(self, event_type: str, handler: Handler) -> None:
        self._handlers[event_type].append(handler)

    def start(self) -> None:
        if not self._handlers or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._consume_forever, name=f"{self.queue}-consumer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        conn = self._consume_conn
        if conn is not None and conn.is_open:
            try:
                conn.add_callback_threadsafe(conn.close)
            except Exception:
                logger.warning("event.consumer_stop_failed")
        if self._publish_conn is not None and self._publish_conn.is_open:
            self._publish_conn.close()

    def _consume_forever(self) -> None:
        import pika

        backoff = 1.0
        while not self._stopping.is_set():
            try:
                self._consume_conn = pika.BlockingConnection(pika.URLParameters(self.url))
                channel = self._consume_conn.channel()
                channel.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
                channel.exchange_declare(DEAD_LETTER_EXCHANGE, exchange_type="fanout", durable=True)
                channel.queue_declare(
                    self.queue, durable=True, arguments={"x-dead-letter-exchange": DEAD_LETTER_EXCHANGE}
                )
                for event_type in self._handlers:
                    channel.queue_bind(self.queue, EXCHANGE, routing_key=event_type)
                channel.basic_qos(prefetch_count=10)
                channel.basic_consume(self.queue, self._on_message)
                logger.info("event.consumer_started", extra={"queue": self.queue})
                backoff = 1.0
                channel.start_consuming()
            except Exception:
                if self._stopping.is_set():
                    break
                logger.warning("event.consumer_reconnect", extra={"backoff_seconds": backoff})
                time.sleep(backoff)
                backoff = min(backoff * 2, 30.0)

    def _on_message(self, channel: Any, method: Any, properties: Any, body: bytes) -> None:
        try:
            event = Event.from_json(body)
            for handler in self._handlers.get(event.event_type, []):
                _dispatch(handler, event)
            channel.basic_ack(method.delivery_tag)
        except Exception:
            logger.exception("event.handler_failed", extra={"routing_key": method.routing_key})
            channel.basic_nack(method.delivery_tag, requeue=False)


def build_event_bus(kind: str, url: str, service_name: str) -> EventBus:
    if kind == "rabbitmq":
        return RabbitMQEventBus(url, service_name)
    return InMemoryEventBus()
