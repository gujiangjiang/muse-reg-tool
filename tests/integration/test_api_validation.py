"""非法输入必须在执行任务、同步邮箱或访问外部网络之前被拒绝。"""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    from backend.webui.app import AUTO_LOOP, app

    def forbidden_start(*args, **kwargs):
        pytest.fail("非法请求不能启动后台任务")

    monkeypatch.setattr(AUTO_LOOP, "start", forbidden_start)
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.parametrize("path,payload", [
    ("/api/auto/start", {"concurrency": 0}),
    ("/api/auto/start", {"concurrency": 21}),
    ("/api/auto/start", {"otp_timeout": 0}),
    ("/api/auto/start", {"max_per_ip": -1}),
    ("/api/auto/start", {"cool_down_seconds": -1}),
    ("/api/auto/start", {"target_count": -1}),
    ("/api/auto/start", {"redeem_mode": "typo"}),
    ("/api/register", {"otp_timeout": 301}),
    ("/api/register", {"email_mode": "custom"}),
    ("/api/register", {"email_mode": "custom", "email": "not-an-email"}),
    ("/api/register", {"email_mode": "typo"}),
    ("/api/register", {"otp_mode": "typo"}),
    ("/api/register", {"manual_timeout": 901}),
    ("/api/register", {"redeem_mode": "typo"}),
    ("/api/register", {"redeem_mode": "single", "invite_code": "  "}),
    ("/api/registered/redeem", {"emails": ["test@example.test"], "redeem_mode": "typo"}),
    ("/api/registered/redeem", {"emails": ["test@example.test"], "redeem_mode": "single"}),
    ("/api/import/icloud_local", {"limit": -1}),
    ("/api/proxy/test", {"proxies": ["proxy.example:8080"], "timeout": 0}),
    ("/api/invites/import", {"text": "OFFLINE-CODE", "max_uses": 0}),
])
def test_invalid_request_returns_validation_error(client, path, payload):
    response = client.post(path, json=payload)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


@pytest.mark.parametrize("query", [
    "/api/accounts?limit=-1",
    "/api/accounts?offset=-1",
    "/api/invites?limit=0",
    "/api/invites?offset=-1",
    "/api/registered?limit=1001",
    "/api/registered?offset=-1",
    "/api/runs?limit=-1",
])
def test_invalid_pagination_is_rejected(client, query):
    assert client.get(query).status_code == 422


def test_default_request_models_remain_valid():
    from backend.webui.app import AutoLoopStartReq, RegisterReq

    assert RegisterReq().otp_timeout == 45
    assert AutoLoopStartReq().concurrency == 3
    assert RegisterReq(redeem_mode="single", invite_code="OFFLINE-CODE").redeem_mode == "single"
