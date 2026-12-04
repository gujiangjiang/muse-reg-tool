from concurrent.futures import ThreadPoolExecutor
import threading

from backend.protocol.musepy.runner import BatchRunner


def test_proxy_is_reserved_before_concurrent_ip_resolution(monkeypatch):
    runner = BatchRunner({'resolve_ip': False})
    runner.PX = ['first.example.test:80', 'second.example.test:80']
    barrier = threading.Barrier(2)

    def resolve(line):
        barrier.wait(timeout=3)
        return '203.0.113.1', True

    monkeypatch.setattr(runner, '_resolve_ip', resolve)
    monkeypatch.setattr('backend.protocol.musepy.runner.random.choice', lambda candidates: candidates[0])
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(runner._pick_proxy) for _ in range(2)]
        chosen = [future.result(timeout=4)[0] for future in futures]
    assert set(chosen) == set(runner.PX)
