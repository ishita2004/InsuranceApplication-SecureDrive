"""RabbitMQ adapter behaviour without a broker: ack on success, dead-letter (nack, no requeue) on failure."""

from types import SimpleNamespace

from insurance_shared.events import Event, RabbitMQEventBus


class FakeChannel:
    def __init__(self) -> None:
        self.acked: list[int] = []
        self.nacked: list[tuple[int, bool]] = []

    def basic_ack(self, tag: int) -> None:
        self.acked.append(tag)

    def basic_nack(self, tag: int, requeue: bool) -> None:
        self.nacked.append((tag, requeue))


def deliver(bus: RabbitMQEventBus, event: Event, tag: int = 1) -> FakeChannel:
    channel = FakeChannel()
    bus._on_message(channel, SimpleNamespace(delivery_tag=tag, routing_key=event.event_type), None,
                    event.to_json().encode())
    return channel


def test_successful_handler_acks_and_sets_correlation_id():
    bus, seen = RabbitMQEventBus("amqp://unused", "svc"), []
    from insurance_shared.logging import correlation_id_var

    bus.subscribe("claim.submitted", lambda e: seen.append((e.payload, correlation_id_var.get())))
    channel = deliver(bus, Event(event_type="claim.submitted", payload={"a": 1}, producer="t", correlation_id="c9"))
    assert channel.acked == [1] and channel.nacked == []
    assert seen == [({"a": 1}, "c9")]


def test_failing_handler_is_dead_lettered():
    bus = RabbitMQEventBus("amqp://unused", "svc")

    def boom(_: Event) -> None:
        raise RuntimeError("handler bug")

    bus.subscribe("claim.submitted", boom)
    channel = deliver(bus, Event.create("claim.submitted", {}, "t"), tag=7)
    assert channel.nacked == [(7, False)] and channel.acked == []


def test_malformed_message_is_dead_lettered():
    channel = FakeChannel()
    RabbitMQEventBus("amqp://unused", "svc")._on_message(
        channel, SimpleNamespace(delivery_tag=3, routing_key="x"), None, b"not json")
    assert channel.nacked == [(3, False)]


def test_start_without_handlers_does_not_spawn_consumer():
    bus = RabbitMQEventBus("amqp://unused", "svc")
    bus.start()
    assert bus._thread is None
