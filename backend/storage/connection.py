"""Connection ownership and locks; the legacy facade supplies its path dynamically."""
from contextlib import contextmanager
import sqlite3
import threading
from backend.paths import database_path

_path_getter = database_path


def configure_path(getter):
    global _path_getter
    _path_getter = getter


_lock = threading.Lock()


_invite_inflight: dict[str, int] = {}


_tls = threading.local()


_all_conns: list[sqlite3.Connection] = []


_conn_pool_lock = threading.Lock()


_conn_generation = 0


@contextmanager
def _transaction():
    """Commit one locked write operation, rolling back any failed statement."""
    with _conn():
        yield


def _conn() -> sqlite3.Connection:
    path = _path_getter()
    target = str(path)
    with _conn_pool_lock:
        if getattr(_tls, "generation", -1) != _conn_generation:
            _tls.conns = {}
            _tls.generation = _conn_generation
        cache = _tls.conns
        con = cache.get(target)
        if con is None:
            path.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(target, check_same_thread=False, timeout=30)
            con.row_factory = sqlite3.Row
            try:
                con.execute("PRAGMA journal_mode=WAL")
            except Exception:
                con.close()
                raise
            cache[target] = con
            _all_conns.append(con)
        return con


def close_thread_connections() -> None:
    """Release connections owned by the current finished worker only."""
    with _conn_pool_lock:
        cache = getattr(_tls, "conns", {})
        connections = list(cache.values())
        cache.clear()
        for connection in connections:
            if connection in _all_conns:
                _all_conns.remove(connection)
    for connection in connections:
        try:
            connection.close()
        except Exception:
            pass


def close_connections() -> None:
    """关闭所有线程缓存的 SQLite 连接（供测试清理或退出时释放 Windows 文件句柄）。"""
    global _conn_generation
    with _conn_pool_lock:
        _conn_generation += 1
        conns = list(_all_conns)
        _all_conns.clear()
    for c in conns:
        try:
            c.close()
        except Exception:
            pass
    if hasattr(_tls, "conns"):
        _tls.conns.clear()
