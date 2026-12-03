"""SQLite 连接生命周期与号池凭据更新回归。"""
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.fixture
def temporary_database(tmp_path, monkeypatch):
    from webui import db

    db.close_connections()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "regressions.db")
    db.init_db()
    yield db
    db.close_connections()


def test_worker_reopens_connection_after_pool_cleanup(temporary_database):
    db = temporary_database
    ready = threading.Event()
    resume = threading.Event()

    def worker():
        assert db.stats()["total"] == 0
        ready.set()
        assert resume.wait(5)
        return db.stats()["total"]

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(worker)
        try:
            assert ready.wait(5)
            db.close_connections()
        finally:
            resume.set()
        assert future.result(timeout=5) == 0
