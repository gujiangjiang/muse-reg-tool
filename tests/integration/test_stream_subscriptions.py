import asyncio

from backend.webui.streams import RunEvents


def test_slow_and_reconnected_subscribers_keep_independent_history():
    events = RunEvents(maxsize=3)
    first, second = events.subscribe(), events.subscribe()
    events.put_nowait('a')
    assert first.get_nowait() == 'a'
    events.put_nowait('b')
    events.put_nowait('c')
    events.put_nowait(None)
    assert [second.get_nowait() for _ in range(3)] == ['b', 'c', None]
    assert [first.get_nowait() for _ in range(3)] == ['b', 'c', None]
    assert [events.subscribe().get_nowait()] == ['b']


def test_two_sse_clients_both_receive_log_status_and_end(monkeypatch):
    from backend.webui import registrar
    from backend.webui.app import api_stream

    events = RunEvents()
    events.put_nowait('offline log')
    events.put_nowait('__EVENT__:{"kind":"done"}')
    events.put_nowait(None)
    monkeypatch.setattr(registrar, '_run_queues', {'shared': events})

    class Request:
        async def is_disconnected(self):
            return False

    async def collect():
        responses = [await api_stream('shared', Request()) for _ in range(2)]
        async def read(response):
            return [chunk async for chunk in response.body_iterator]
        return await asyncio.gather(*(read(response) for response in responses))

    first, second = asyncio.run(collect())
    assert first == second
    assert [chunk.splitlines()[0] for chunk in first] == ['event: log', 'event: status', 'event: end']
    assert registrar.get_run_queue('shared') is events
