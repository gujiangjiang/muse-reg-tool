"""保护重构前公开 API、导出字节和存储合并约定。"""
import json
from pathlib import Path

import pytest


def test_openapi_contract_matches_approved_baseline():
    from backend.webui.app import app

    expected = json.loads((Path(__file__).parents[1] / "contracts" / "openapi.json").read_text())
    assert app.openapi() == expected
    assert sum(len(methods) for path, methods in expected["paths"].items() if path.startswith("/api/")) == 41


@pytest.mark.parametrize("format_id,expected", [
    ("email_sess", "user@example.test----session"),
    ("hatch_sess", "session"),
    ("email_own_code", "user@example.test----OWN"),
    ("own_codes", "OWN"),
    ("full_line", "user@example.test----account----session----OWN"),
    ("full_relay", "user@example.test----session----OWN----https://relay.example.test"),
])
def test_text_export_bytes_remain_stable(format_id, expected):
    from backend.webui.export_formats import render_text

    row = {"email": "user@example.test", "session_token": "session", "account_id": "account",
           "own_code": "OWN", "relay_url": "https://relay.example.test"}
    assert render_text([row], format_id).encode("utf-8") == expected.encode("utf-8")


def test_json_export_contract_and_empty_own_codes():
    from backend.webui.export_formats import list_formats, render_bytes, render_text

    assert [item["id"] for item in list_formats()] == [
        "email_sess", "hatch_sess", "email_own_code", "own_codes", "full_line", "full_relay", "json_all",
    ]
    payload = json.loads(render_bytes([{"email": "user@example.test"}], "json_all"))
    assert payload == [{
        "email": "user@example.test", "status": "", "stage": "", "account_id": "", "own_code": "",
        "used_invite_code": "", "hatch_sess": "", "frl_access_token": "", "vm_id": "", "ip": "",
        "relay_url": "", "first_name": "", "last_name": "", "date_of_birth": "",
    }]
    assert render_text([{"own_code": ""}, {"own_code": "A"}], "own_codes") == "A"


def test_registered_merge_preserves_credentials_and_creation(tmp_path, monkeypatch):
    from backend.webui import db

    db.close_connections()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "contract.db")
    db.init_db()
    try:
        db.save_registered({"email": "USER@example.test", "status": "redeemed", "session_token": "session",
                            "own_code": "OWN", "first_name": "Name"})
        before = db.get_registered("user@example.test")
        db.save_registered({"email": "user@example.test", "status": "activated", "session_token": "", "stage": "invite"})
        after = db.get_registered("user@example.test")
        assert after["status"] == "redeemed"
        assert after["session_token"] == before["session_token"]
        assert after["cookie_header"] == "hatch_sess=session"
        assert after["created_at"] == before["created_at"]
        assert after["own_code"] == "OWN" and after["extra"]["first_name"] == "Name"
    finally:
        db.close_connections()
