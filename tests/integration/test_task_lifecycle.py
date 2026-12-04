"""任务初始化、在途所有权与终态回收故障注入。"""
import queue
import threading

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
