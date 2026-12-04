"""任务初始化、在途所有权与终态回收故障注入。"""
import queue
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def task_store(tmp_path, monkeypatch):
    from backend.webui import db, registrar

    db.close_connections()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "tasks.db")
    db.init_db()
    monkeypatch.setattr(registrar, "LOG_DIR", tmp_path)
    monkeypatch.setattr(registrar, "_run_queues", {})
    monkeypatch.setattr(registrar, "_run_verifications", {})
    monkeypatch.setattr(registrar, "_finished_queues", {})
    db.set_setting("mail_source", "icloud_relay")
    db.import_accounts("task@example.test----https://relay.example.test", kind="icloud_relay")
    yield db, registrar
    db.close_connections()


def test_thread_start_failure_releases_claim_and_marks_run(task_store, monkeypatch):
    db, registrar = task_store
    account = db.claim_account("task@example.test")

    def fail(*args, **kwargs):
        raise RuntimeError("injected thread failure")

    monkeypatch.setattr(threading.Thread, "start", fail)
    with pytest.raises(RuntimeError, match="injected thread failure"):
        registrar.start_registration(account, {"mail_source": "icloud_relay"})
    assert db.get_account(account["email"])["status"] == "available"
    assert db.list_runs()[0]["status"] == "failed"
    assert not registrar._run_queues and not registrar._run_verifications


def test_log_creation_failure_emits_end_and_releases_claim(task_store, monkeypatch, tmp_path):
    db, registrar = task_store
    account = db.claim_account("task@example.test")
    db.create_run("log-failure", account["email"], "unused")
    messages = queue.Queue()
    registrar._run_queues["log-failure"] = messages

    def fail(*args, **kwargs):
        raise OSError("injected log failure")

    monkeypatch.setattr(registrar, "QueueLogHandler", fail)
    registrar._do_register("log-failure", account, {"mail_source": "icloud_relay"}, tmp_path / "unused")
    assert db.get_run("log-failure")["status"] == "failed"
    assert db.get_account(account["email"])["status"] == "available"
    assert None in list(messages.queue)
    assert registrar._current_run.run_id is None


def test_claimed_provider_and_settings_are_frozen_before_thread_runs(task_store, monkeypatch):
    db, registrar = task_store
    account = db.claim_account("task@example.test")
    captured = []

    class DeferredThread:
        def __init__(self, *, args, **kwargs):
            captured.append(args[2])
        def start(self):
            pass

    db.set_setting("mail_source", "cf_temp")
    db.set_setting("cf_admin_token", "before")
    monkeypatch.setattr(registrar.threading, "Thread", DeferredThread)
    registrar.start_registration(account, {})
    db.set_setting("cf_admin_token", "after")
    assert captured[0]["mail_source"] == "icloud_relay"
    assert captured[0]["mail_settings"]["cf_admin_token"] == "before"


@pytest.mark.parametrize("failed", [False, True])
def test_terminal_events_keep_original_database_order_and_release_resources(task_store, monkeypatch, tmp_path, failed):
    db, registrar = task_store
    account = db.claim_account("task@example.test")
    run_id = "outcome-order"
    db.create_run(run_id, account["email"], "unused")
    registrar._run_queues[run_id] = queue.Queue()
    result = registrar.MuseRegisterResult(email=account["email"], account_id="uid", session_token="session",
                                          registered=True, status="registered_waitlist" if failed else "activated")
    protocol = SimpleNamespace(result=result, run_register=Mock(return_value=result))
    if failed:
        protocol.run_register.side_effect = registrar.MuseFlowError(
            "offline waitlist", stage="session_bootstrap", category="region_waitlist", registered=True,
        )
    monkeypatch.setattr(registrar, "MuseFlow", lambda **kwargs: protocol)
    states = []
    original_emit = registrar._emit_status

    def emit(rid, kind, payload):
        states.append((kind, db.get_run(rid)["status"]))
        original_emit(rid, kind, payload)

    monkeypatch.setattr(registrar, "_emit_status", emit)
    registrar._do_register(run_id, account, {"mail_source": "icloud_relay", "otp_mode": "manual"}, tmp_path / "outcome.log")
    assert states == [("phase", "running"), ("error", "failed") if failed else ("done", "running")]
    assert db.get_run(run_id)["status"] == ("failed" if failed else "done")
    assert db.get_registered(account["email"])["session_token"] == "session"
    assert db.get_account(account["email"])["status"] == "done"
    messages = list(registrar._run_queues[run_id].queue)
    assert messages[-1] is None
    assert registrar._current_run.run_id is None
    assert run_id in registrar._finished_queues and run_id not in registrar._run_verifications
