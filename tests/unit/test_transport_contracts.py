"""代理输入差异与原会话 TLS 重试契约。"""
from unittest.mock import Mock

import pytest

from backend.network.http_client import normalize_proxy as http_proxy
from backend.protocol.musepy.client import normalize_proxy as protocol_proxy
from backend.protocol.musepy.runner import mkproxy


@pytest.mark.parametrize("raw,expected", [
    (None, None), (" ", None), ("host:80", "http://host:80"),
    ("host:80:user:pass", "http://user:pass@host:80"),
    ("user:pass@host:80", "http://user:pass@host:80"),
    ("socks5://host:80", "socks5h://host:80"),
    ("https://host:80", "https://host:80"), ("host", "http://host"),
])
def test_normalizers_preserve_existing_matrix(raw, expected):
    assert http_proxy(raw) == protocol_proxy(raw) == expected


def test_cli_proxy_keeps_strict_and_scheme_preserving_behavior():
    assert mkproxy("socks5://host:80") == "socks5://host:80"
    assert mkproxy("host:80:u:p") == "http://u:p@host:80"
    with pytest.raises(ValueError, match="proxy_line_format"):
        mkproxy("host")


@pytest.mark.parametrize("module,backoff", [
    ("backend.network.http_client", 1.5), ("backend.protocol.musepy.client", 1.2),
])
def test_tls_retry_preserves_session_and_backoff(module, backoff, monkeypatch):
    import importlib
    from backend.network import tls_retry

    sleep = Mock()
    monkeypatch.setattr(tls_retry.time, "sleep", sleep)
    inner = Mock()
    inner.get.side_effect = [RuntimeError("curl: (35) TLS"), RuntimeError("sslerror"), "ok"]
    wrapped = importlib.import_module(module)._TlsRetrySession(inner)
    assert wrapped.get("https://example.test") == "ok"
    assert [call.args[0] for call in sleep.call_args_list] == [backoff, backoff * 2]
    wrapped.trust_env = False
    assert inner.trust_env is False
    assert wrapped.cookies is inner.cookies
    inner.post.side_effect = RuntimeError("business rejection")
    with pytest.raises(RuntimeError, match="business rejection"):
        wrapped.post("https://example.test")
    assert inner.post.call_count == 1
