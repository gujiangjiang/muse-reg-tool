"""Bounded per-run event history and non-blocking SSE queue transport."""
import asyncio
from collections import deque
import queue
import threading
import time

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}
HEARTBEAT = object()


class RunEvents:
    """Each subscriber owns a cursor; a slow reader cannot consume another's end."""
    def __init__(self, maxsize=2500):
        self._items = deque(maxlen=maxsize)
        self._sequence = 0
        self._lock = threading.Lock()
        self._legacy = self.subscribe()

    def put_nowait(self, message):
        with self._lock:
            self._sequence += 1
            self._items.append((self._sequence, message))

    def subscribe(self):
        return RunSubscription(self)

    def get_nowait(self):
        return self._legacy.get_nowait()


class RunSubscription:
    def __init__(self, events):
        self._events = events
        self._cursor = 0

    def get_nowait(self):
        with self._events._lock:
            for sequence, message in self._events._items:
                if sequence > self._cursor:
                    self._cursor = sequence
                    return message
        raise queue.Empty


async def queue_messages(messages, request, *, heartbeat):
    last_heartbeat = time.monotonic()
    while not await request.is_disconnected():
        try:
            message = messages.get_nowait()
        except queue.Empty:
            if time.monotonic() - last_heartbeat >= heartbeat:
                yield HEARTBEAT
                last_heartbeat = time.monotonic()
            await asyncio.sleep(0.2)
            continue
        yield message
        if message is None:
            return
