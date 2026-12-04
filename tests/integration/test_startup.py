"""启动器需拒绝已占用端口，并在首页可用后才打开浏览器。"""
import importlib.util
import socket
import sys
import threading
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest


ENTRY = Path(__file__).resolve().parents[2] / "scripts" / "start_webui.py"
SPEC = importlib.util.spec_from_file_location("muse_start_webui", ENTRY)
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)


def test_occupied_port_exits_before_starting_or_opening_browser(monkeypatch, capsys):
    import uvicorn

    run = Mock()
    browser = Mock()
    monkeypatch.setattr(uvicorn, "run", run)
    monkeypatch.setattr(launcher.webbrowser, "open", browser)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        monkeypatch.setattr(sys, "argv", [str(ENTRY), "--port", str(port)])
        with pytest.raises(SystemExit) as exc:
            launcher.main()
    assert exc.value.code == 2
    assert "端口已被占用" in capsys.readouterr().err
    run.assert_not_called()
    browser.assert_not_called()


def test_browser_waits_for_successful_homepage_and_bypasses_proxy(monkeypatch):
    url = "http://127.0.0.1:8766/"
    response = Mock(status=200)
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    opener = Mock()
    opener.open.side_effect = [
        URLError("connection refused"),
        HTTPError(url, 500, "Internal Server Error", {}, None),
        response,
    ]
    factory = Mock(return_value=opener)
    browser = Mock()
    monkeypatch.setattr(launcher, "build_opener", factory)
    monkeypatch.setattr(launcher.webbrowser, "open", browser)
    stopped = Mock()
    stopped.is_set.return_value = False

    launcher.open_browser_when_ready(url, stopped)

    assert factory.call_args.args[0].proxies == {}
    assert opener.open.call_count == 3
    browser.assert_called_once_with(url)


def test_browser_does_not_open_after_startup_is_cancelled(monkeypatch):
    browser = Mock()
    opener = Mock()
    monkeypatch.setattr(launcher, "build_opener", Mock(return_value=opener))
    monkeypatch.setattr(launcher.webbrowser, "open", browser)
    stopped = threading.Event()
    stopped.set()

    launcher.open_browser_when_ready("http://127.0.0.1:8766/", stopped)

    opener.open.assert_not_called()
    browser.assert_not_called()


def test_browser_stops_waiting_after_deadline(monkeypatch):
    browser = Mock()
    opener = Mock()
    monkeypatch.setattr(launcher, "build_opener", Mock(return_value=opener))
    monkeypatch.setattr(launcher, "time", Mock(monotonic=Mock(side_effect=[0, 31])))
    monkeypatch.setattr(launcher.webbrowser, "open", browser)

    launcher.open_browser_when_ready("http://127.0.0.1:8766/", threading.Event())

    opener.open.assert_not_called()
    browser.assert_not_called()


def test_server_failure_cancels_pending_browser(monkeypatch):
    import uvicorn

    thread = Mock()
    monkeypatch.setattr(launcher, "check_listen_address", Mock())
    monkeypatch.setattr(launcher.threading, "Thread", thread)
    monkeypatch.setattr(uvicorn, "run", Mock(side_effect=RuntimeError("startup failed")))
    monkeypatch.setattr(sys, "argv", [str(ENTRY)])

    with pytest.raises(RuntimeError, match="startup failed"):
        launcher.main()

    stopped = thread.call_args.kwargs["args"][1]
    assert stopped.is_set()


def test_no_browser_option_skips_readiness_thread(monkeypatch):
    import uvicorn

    thread = Mock()
    run = Mock()
    monkeypatch.setattr(launcher, "check_listen_address", Mock())
    monkeypatch.setattr(launcher.threading, "Thread", thread)
    monkeypatch.setattr(uvicorn, "run", run)
    monkeypatch.setattr(sys, "argv", [str(ENTRY), "--no-browser"])

    launcher.main()

    run.assert_called_once()
    thread.assert_not_called()
