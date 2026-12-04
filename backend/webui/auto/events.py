"""批量快照与订阅广播；订阅列表及锁仍属于控制器。"""
import queue
import time

from backend.network.proxy_cli import proxy_endpoint


def subscribe(owner) -> queue.Queue:
    q: queue.Queue = queue.Queue(maxsize=100)
    with owner._lock:
        owner._subscribers.append(q)
    try:
        q.put_nowait({"kind": "state", "data": owner._snapshot()})
    except queue.Full:
        pass
    return q


def unsubscribe(owner, q: queue.Queue):
    with owner._lock:
        try:
            owner._subscribers.remove(q)
        except ValueError:
            pass


def snapshot(owner, db) -> dict:
    with owner._lock:
        stats = db.stats()
        inv = db.invite_stats()
        workers_info = [
            {
                "id": wid,
                "email": info.get("email", ""),
                "run_id": info.get("run_id", ""),
                "proxy": proxy_endpoint(info.get("proxy", "")) or "直连",
                "uses": info.get("uses", 0),
                "started_at": info.get("started_at", 0),
            }
            for wid, info in sorted(owner._worker_status.items())
        ]
        return {
            "state": owner._state,
            "started_at": owner._started_at,
            "elapsed": (time.time() - owner._started_at) if owner._started_at else 0,
            "registered_ok": owner._registered_ok,
            "registered_waitlist": owner._registered_waitlist,
            "registered_fail": owner._registered_fail,
            "ip_switches": owner._ip_switches,
            "max_per_ip": owner._max_per_ip,
            "target_count": owner._target_count,
            "remaining": (
                max(0, owner._target_count - owner._registered_ok)
                if owner._target_count else None
            ),
            "concurrency": owner._concurrency,
            "proxy_pool_size": len(owner._proxy_pool),
            "stop_on_reject": owner._stop_on_reject,
            "workers": workers_info,
            "last_message": owner._last_message,
            "pool_stats": stats,
            "invite_stats": inv,
        }


def broadcast(owner, kind: str, data):
    with owner._lock:
        subs = list(owner._subscribers)
    for q in subs:
        try:
            q.put_nowait({"kind": kind, "data": data})
        except queue.Full:
            pass
