"""临时数据库下验证 API → 任务线程 → 人工输入 → 注册保存的完整交互。"""
import asyncio
import queue
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.webui.verification import RunVerification, VerificationConflict


@pytest.fixture
def environment(tmp_path, monkeypatch):
    from backend.webui import db, registrar
    from backend.webui.app import app

    db.close_connections()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "manual.db")
    db.init_db()
    monkeypatch.setattr(registrar, "LOG_DIR", tmp_path)
    events = queue.Queue()
    original_emit = registrar._emit_status

    def emit(run_id, kind, payload=""):
        original_emit(run_id, kind, payload)
        if kind in {"verification_required", "done", "error"}:
            events.put((run_id, kind, payload))

    monkeypatch.setattr(registrar, "_emit_status", emit)
    protocol = MagicMock()
    protocol.restart.return_value = "offline-csrf"
    protocol.tos_content_version = "test"
    protocol.confirm_otp.return_value = {"registration_state": "completion_required"}
    protocol.register_completion.return_value = {"auth_meta_session": {
        "frl_access_token": "secret-access-token", "frl_account_id": "offline-id"}}
    protocol.confirm_two_factor.return_value = protocol.register_completion.return_value
    protocol.session_cookie.return_value = "secret-session-token"
    protocol.activate_session.return_value = {}
    protocol.is_live.return_value = True
    monkeypatch.setattr("backend.registration.flow.MuseClient", lambda **kwargs: protocol)
    monkeypatch.setattr("backend.registration.flow.time.sleep", lambda seconds: None)
    with TestClient(app) as client:
        yield client, db, registrar, events, protocol
    for thread in threading.enumerate():
        if thread.name.startswith("register-"):
            verification = registrar.get_verification(thread.name.removeprefix("register-"))
            if verification and verification.snapshot():
                verification.cancel()
            thread.join(timeout=3)
            assert not thread.is_alive()
    db.close_connections()


def start(client, **kwargs):
    response = client.post("/api/register", json={
        "email_mode": "custom", "email": "custom@example.test", "redeem_mode": "none",
        "send_caa": False, "send_falco": False, "resolve_ip": False, **kwargs,
    })
    assert response.status_code == 200, response.text
    return response.json()["run_id"]


def wait_finished(events, run_id):
    event = events.get(timeout=3)
    assert event[0] == run_id and event[1] in {"done", "error"}
    for thread in threading.enumerate():
        if thread.name == f"register-{run_id}":
            thread.join(timeout=3)
            assert not thread.is_alive()
    return event


def test_custom_registration_ignores_global_source_and_does_not_claim_pool(environment):
    client, db, registrar, events, protocol = environment
    db.set_setting("mail_source", "not-configured")
    db.import_accounts("custom@example.test----password----client----offline-refresh-token-value", kind="outlook")
    run_id = start(client, email="  Custom@Example.Test  ")
    assert events.get(timeout=3)[1] == "verification_required"
    state = client.get(f"/api/runs/{run_id}/state").json()
    prompt = state["verification"]
    assert prompt["email"] == "custom@example.test"
    assert db.get_account(prompt["email"])["status"] == "available"
    assert client.post(f"/api/runs/{run_id}/verification", json={
        "request_id": prompt["request_id"], "code": "000123"}).status_code == 200
    assert wait_finished(events, run_id)[1] == "done"
    state = client.get(f"/api/runs/{run_id}/state").json()
    assert state["status"] == "done" and state["verification"] is None
    assert state["result"]["session_token_len"] == len("secret-session-token")
    assert "secret-session-token" not in str(state) and "secret-access-token" not in str(state)
    assert db.get_account(prompt["email"])["status"] == "available"
    assert "000123" not in (registrar.LOG_DIR / f"{run_id}.log").read_text()


def test_pool_manual_cancel_releases_claimed_address(environment):
    client, db, registrar, events, protocol = environment
    db.set_setting("mail_source", "outlook")
    db.import_accounts("pooled@example.test----password----client----offline-refresh-token-value", kind="outlook")
    run_id = start(client, email_mode="pool", otp_mode="manual", email="pooled@example.test")
    assert events.get(timeout=3)[1] == "verification_required"
    assert db.get_account("pooled@example.test")["status"] == "in_use"
    assert client.post(f"/api/runs/{run_id}/cancel-verification").status_code == 200
    assert wait_finished(events, run_id)[1] == "error"
    assert db.get_account("pooled@example.test")["status"] == "available"
    assert db.get_run(run_id)["error_category"] == "cancelled"
    protocol.register_completion.assert_not_called()


def test_stale_invalid_and_duplicate_submissions_are_rejected(environment):
    client, db, registrar, events, protocol = environment
    run_id = start(client)
    _, _, prompt = events.get(timeout=3)
    endpoint = f"/api/runs/{run_id}/verification"
    assert client.post(endpoint, json={"request_id": "stale", "code": "123456"}).status_code == 409
    for code in ["12345", "１２３４５６", "abcdef"]:
        assert client.post(endpoint, json={"request_id": prompt["request_id"], "code": code}).status_code == 422
    assert client.post(endpoint, json={"request_id": prompt["request_id"], "action": "resend"}).status_code == 409
    assert client.get(f"/api/runs/{run_id}/state").json()["verification"]["request_id"] == prompt["request_id"]
    assert client.post(endpoint, json={"request_id": prompt["request_id"], "code": " 012 345 "}).status_code == 200
    assert client.post(endpoint, json={"request_id": prompt["request_id"], "code": "012345"}).status_code == 409
    assert wait_finished(events, run_id)[1] == "done"


def test_disconnect_preserves_queue_for_refresh(environment):
    client, db, registrar, events, protocol = environment
    from backend.webui.app import api_stream

    run_id = start(client)
    assert events.get(timeout=3)[1] == "verification_required"
    original_queue = registrar.get_run_queue(run_id)

    class DisconnectedRequest:
        async def is_disconnected(self):
            return True

    async def disconnect():
        response = await api_stream(run_id, DisconnectedRequest())
        async for _ in response.body_iterator:
            pytest.fail("已经断开的页面不应消费事件")

    asyncio.run(disconnect())
    assert registrar.get_run_queue(run_id) is original_queue
    assert client.get(f"/api/runs/{run_id}/state").json()["verification"]["kind"] == "email_otp"


@pytest.mark.parametrize("method_type,length,code", [("TOTP", 6, "654321"), ("SMS", 6, "654321"),
                                                    ("RECOVERY_CODES", 8, "ab12cd34"), ("ADMIN_CODES", 8, "ad12cd34")])
def test_api_can_select_and_submit_two_factor_method(environment, method_type, length, code):
    client, db, registrar, events, protocol = environment
    chosen = {"method_id": "chosen", "method_type": method_type, "label": "Chosen method", "code_length": length}
    other = {"method_id": "other", "method_type": "ADMIN_CODES", "label": "Other method", "code_length": 6}
    protocol.confirm_otp.return_value = {"registration_state": "two_factor_required", "two_factor_methods": [chosen, other]}
    run_id = start(client)
    endpoint = f"/api/runs/{run_id}/verification"
    _, _, prompt = events.get(timeout=3)
    assert client.post(endpoint, json={"request_id": prompt["request_id"], "code": "123456"}).status_code == 200
    _, _, prompt = events.get(timeout=3)
    assert prompt["kind"] == "two_factor_method"
    assert client.post(endpoint, json={"request_id": prompt["request_id"], "action": "select_method",
                                      "method_id": "unknown"}).status_code == 422
    assert client.post(endpoint, json={"request_id": prompt["request_id"], "action": "select_method",
                                      "method_id": "chosen"}).status_code == 200
    _, _, prompt = events.get(timeout=3)
    assert prompt["kind"] == "two_factor" and prompt["code_length"] == length
    assert client.post(endpoint, json={"request_id": prompt["request_id"], "code": code}).status_code == 200
    assert wait_finished(events, run_id)[1] == "done"
    protocol.confirm_two_factor.assert_called_once_with("chosen", code)
    protocol.register_completion.assert_not_called()


def test_state_reports_interrupted_tasks_after_service_restart(environment):
    client, db, registrar, events, protocol = environment
    db.create_run("before-restart", "restart@example.test", "unused.log")
    state = client.get("/api/runs/before-restart/state").json()
    assert state["status"] == "interrupted" and state["verification"] is None
    assert state["result"]["category"] == "interrupted"


def test_parallel_manual_tasks_do_not_share_codes():
    pending = queue.Queue()
    channels = [RunVerification(lambda kind, payload, i=i: pending.put((i, payload))
                                if kind == "verification_required" else None) for i in range(2)]
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(channel.request, "email_otp", {
            "timeout": 3, "code_length": 6, "numeric": True,
        }) for channel in channels]
        prompts = dict(pending.get(timeout=3) for _ in range(2))
        with pytest.raises(VerificationConflict):
            channels[0].submit(prompts[1]["request_id"], "code", code="222222")
        channels[1].submit(prompts[1]["request_id"], "code", code="222222")
        channels[0].submit(prompts[0]["request_id"], "code", code="111111")
        assert [future.result(timeout=3)["code"] for future in futures] == ["111111", "222222"]


def test_expired_challenge_is_cleared_and_cannot_be_submitted():
    prompts = []
    channel = RunVerification(lambda kind, payload: prompts.append(payload) if kind == "verification_required" else None)
    with pytest.raises(TimeoutError):
        channel.request("email_otp", {"timeout": 0, "code_length": 6})
    assert channel.snapshot() is None
    with pytest.raises(VerificationConflict):
        channel.submit(prompts[0]["request_id"], "code", code="123456")


def test_sse_event_keeps_event_kind_and_challenge_kind_separate(monkeypatch):
    import json
    from backend.webui import registrar

    messages = queue.Queue()
    monkeypatch.setattr(registrar, "_run_queues", {"test": messages})
    registrar._emit_status("test", "verification_required", {"kind": "two_factor_method", "methods": []})
    event = json.loads(messages.get_nowait().removeprefix("__EVENT__:"))
    assert event["kind"] == "verification_required"
    assert event["verification"]["kind"] == "two_factor_method"


def test_full_log_buffer_does_not_block_verification_or_completion(monkeypatch):
    from backend.webui import registrar

    messages = queue.Queue(maxsize=1)
    messages.put("old log")
    monkeypatch.setattr(registrar, "_run_queues", {"test": messages})
    registrar._emit_status("test", "verification_required", {"kind": "email_otp"})
    assert "verification_required" in messages.get_nowait()
    messages.put("last log")
    registrar._queue_message("test", None)
    assert messages.get_nowait() is None
