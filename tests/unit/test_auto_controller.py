import threading
from types import SimpleNamespace
from unittest.mock import Mock

from backend.webui.auto_loop import AutoLoopController, AutoLoopState


def test_stop_keeps_waiting_for_actual_terminal_state(monkeypatch):
    controller = AutoLoopController()
    controller._stop_event.set()
    get_run = Mock(side_effect=[{'status': 'running'}, {'status': 'running'}, {'status': 'done'}])
    monkeypatch.setattr('backend.webui.auto_loop.db.get_run', get_run)
    monkeypatch.setattr('backend.webui.auto_loop.time.sleep', lambda _: None)
    assert controller._wait_run_finish('offline')['status'] == 'done'
    assert get_run.call_count == 3


def test_last_target_slot_is_reserved_before_slow_start(monkeypatch):
    controller = AutoLoopController()
    controller._state = AutoLoopState.RUNNING
    controller._target_count = 1
    entered, release = threading.Event(), threading.Event()
    launches, errors = [], []

    def start(account, options):
        launches.append(account['email'])
        entered.set()
        assert release.wait(3)
        return 'offline-run'

    monkeypatch.setattr('backend.webui.auto_loop.db.get_setting', lambda *args: 'cf_temp')
    monkeypatch.setattr('backend.webui.auto_loop.get_provider_class', lambda _: SimpleNamespace(pooled=False))
    monkeypatch.setattr('backend.webui.auto_loop.registrar.start_registration', start)
    monkeypatch.setattr(controller, '_wait_run_finish', lambda _: {'status': 'done'})
    monkeypatch.setattr(controller, '_broadcast', lambda *args: None)
    monkeypatch.setattr(controller, '_snapshot', lambda: {})

    def work(index):
        try:
            controller._worker_loop(index)
        except BaseException as error:
            errors.append(error)

    first = threading.Thread(target=work, args=(0,))
    second = threading.Thread(target=work, args=(1,))
    first.start()
    assert entered.wait(3)
    second.start()
    second.join(timeout=3)
    release.set()
    first.join(timeout=3)
    assert not first.is_alive() and not second.is_alive() and not errors
    assert len(launches) == controller._registered_ok == 1
    assert not controller._reservations


def test_shared_proxy_is_not_free_until_all_holders_release():
    controller = AutoLoopController()
    controller._proxy_pool = ['proxy.example.test:80']
    first, second = controller._pick_proxy(), controller._pick_proxy()
    assert first == second
    controller._release_proxy(first)
    assert controller._proxy_claims[second] == 1
    controller._release_proxy(second)
    assert not controller._proxy_claims
