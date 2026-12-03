"""离线测试统一使用临时运行目录，并阻止意外外部网络请求。"""
import os
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


def pytest_configure(config):
    sandbox = tempfile.TemporaryDirectory(prefix="muse-reg-tests-")
    config._muse_sandbox = sandbox
    root = Path(sandbox.name)
    paths = {
        "MUSE_DB_PATH": str(root / "webui.db"),
        "MUSE_LOG_DIR": str(root / "logs"),
        "ICLOUD_DB_PATH": str(root / "icloud.db"),
    }
    config._muse_env = {key: os.environ.get(key) for key in paths}
    os.environ.update(paths)


def pytest_unconfigure(config):
    db = sys.modules.get("muse_reg.webui.db")
    if db is not None:
        db.close_connections()
    sandbox = getattr(config, "_muse_sandbox", None)
    if sandbox is not None:
        sandbox.cleanup()
    for key, value in getattr(config, "_muse_env", {}).items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


@pytest.fixture(autouse=True)
def offline_network():
    def blocked(*args, **kwargs):
        raise AssertionError("离线测试禁止真实网络请求，请使用 mock")

    with ExitStack() as stack:
        for target in (
            "curl_cffi.requests.Session.request",
            "requests.sessions.Session.request",
            "urllib.request.urlopen",
            "socket.create_connection",
        ):
            stack.enter_context(patch(target, side_effect=blocked))
        yield
