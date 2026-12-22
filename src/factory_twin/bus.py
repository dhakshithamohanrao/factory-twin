"""The only connection between the factory and the twin.

`MqttBus` is used when they run as separate services. `MemoryBus` has the same behavior inside
one process, for tests and for running without a broker.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any, Protocol

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

EVENTS = "factory/events"
HEARTBEAT = "factory/heartbeat"
COMMANDS = "factory/commands"

Message = dict[str, Any]
Handler = Callable[[Message], None]
log = logging.getLogger(__name__)


class Bus(Protocol):
    def publish(self, topic: str, message: Message) -> None: ...
    def subscribe(self, topic: str, handler: Handler) -> None: ...
    def close(self) -> None: ...


class MemoryBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = {}

    def publish(self, topic: str, message: Message) -> None:
        text = json.dumps(message)  # the same limits as on the network
        for handler in self._handlers.get(topic, []):
            handler(json.loads(text))

    def subscribe(self, topic: str, handler: Handler) -> None:
        self._handlers.setdefault(topic, []).append(handler)

    def close(self) -> None:
        self._handlers.clear()


class MqttBus:
    """Delivers each message at least once, so receivers must handle repeats."""

    def __init__(self, host: str, port: int = 1883, client_id: str = "") -> None:
        self._handlers: dict[str, list[Handler]] = {}
        self._client = mqtt.Client(CallbackAPIVersion.VERSION2, client_id=client_id)
        self._client.on_connect = self._connected
        self._client.on_message = self._received
        self._client.connect_async(host, port)
        self._client.loop_start()

    def publish(self, topic: str, message: Message) -> None:
        self._client.publish(topic, json.dumps(message), qos=1)

    def subscribe(self, topic: str, handler: Handler) -> None:
        self._handlers.setdefault(topic, []).append(handler)
        if self._client.is_connected():
            self._client.subscribe(topic, qos=1)

    def close(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()

    def _connected(self, client: mqtt.Client, *_: Any) -> None:
        # Also after a lost connection, because the broker forgets subscriptions.
        for topic in self._handlers:
            client.subscribe(topic, qos=1)

    def _received(self, _client: mqtt.Client, _data: Any, message: mqtt.MQTTMessage) -> None:
        for handler in self._handlers.get(message.topic, []):
            try:
                handler(json.loads(message.payload))
            except Exception:
                log.exception("could not handle a message on %s", message.topic)
