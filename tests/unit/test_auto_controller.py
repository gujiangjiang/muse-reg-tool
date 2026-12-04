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


def worker_harness(monkeypatch, controller, start, results):
    events = []
    monkeypatch.setattr('backend.webui.auto_loop.db.get_setting', lambda *args: 'cf_temp')
    monkeypatch.setattr('backend.webui.auto_loop.get_provider_class', lambda _: SimpleNamespace(pooled=False))
    monkeypatch.setattr('backend.webui.auto_loop.registrar.start_registration', start)
    monkeypatch.setattr('backend.webui.auto_loop.time.sleep', lambda _: None)
    monkeypatch.setattr(controller, '_snapshot', lambda: {})
    monkeypatch.setattr(controller, '_broadcast', lambda kind, data: events.append((kind, data)))
    monkeypatch.setattr(controller, '_wait_run_finish', Mock(side_effect=results))
    controller._state = AutoLoopState.RUNNING
    controller._target_count = 1
    controller._stop_on_reject = False
    return events


def test_waitlist_does_not_consume_success_target(monkeypatch):
    controller = AutoLoopController()
    starts = Mock(side_effect=['waitlist', 'success'])
    events = worker_harness(monkeypatch, controller, starts, [
        {'status': 'failed', 'error_category': 'region_waitlist'}, {'status': 'done'},
    ])
    controller._worker_loop(0)
    assert starts.call_count == 2
    assert (controller._registered_ok, controller._registered_waitlist, controller._registered_fail) == (1, 1, 0)
    assert not controller._reservations and not controller._worker_status
    assert [data['ok'] for kind, data in events if kind == 'run_finished'] == [False, True]


def test_start_failure_returns_target_reservation_for_replacement(monkeypatch):
    controller = AutoLoopController()
    starts = Mock(side_effect=[RuntimeError('offline start failure'), 'success'])
    worker_harness(monkeypatch, controller, starts, [{'status': 'done'}])
    controller._worker_loop(0)
    assert starts.call_count == 2
    assert controller._registered_ok == 1 and not controller._reservations


def test_pre_send_retry_keeps_email_and_changes_proxy(monkeypatch):
    controller = AutoLoopController()
    starts = Mock(side_effect=['network-failure', 'success'])
    worker_harness(monkeypatch, controller, starts, [
        {'status': 'failed', 'error_category': 'pre_send_network'}, {'status': 'done'},
    ])
    controller._proxy_pool = ['first.example.test:80', 'second.example.test:80']
    controller._worker_loop(0)
    first, second = starts.call_args_list
    assert first.args[0]['email'] == second.args[0]['email']
    assert first.args[1]['proxy'] != second.args[1]['proxy']
    assert controller._ip_switches == 1 and controller._registered_fail == 0
    assert not controller._proxy_claims and not controller._reservations
