"""Muse 全自动批量调度控制器（对齐 protocol/musepy/runner.py 调度语义）。

核心调度特性：
- Worker 独占 sticky 代理（claim / release）：不抢其他 worker 的代理，池耗尽才共享。
- max_per_ip：按每个代理的验证成功数计数（默认 6），达上限自动释放并切换其他代理。
- pre-send 传输失败换代理重试：在发出 OTP 前（ip_check / bootstrap / restart）遇到网络失败，
  零副作用释放坏代理、标记内存黑名单，同邮箱换代理重试最多 3 次，不浪费邮箱。
- stop_on_reject（默认开启）：遇到 region_waitlist（地区受限，账号已保留）、server_rejected、
  OTP 超时或邀请码耗尽时自动暂停整批并推送告警横幅，防止烧号；用户排查后可随时点击恢复。
"""
from __future__ import annotations

import logging
import queue
import random
import threading
import time
from typing import Optional

from backend.mail.providers import MailProviderError, get_provider_class
from backend.network.proxy_cli import proxy_endpoint

from . import db, registrar
from .auto import events, proxy_pool, worker
from .auto.state import AutoLoopState, parse_proxy_pool as _parse_proxy_pool

logger = logging.getLogger("auto_loop")


class AutoLoopController:
    def __init__(self):
        self._lock = threading.RLock()
        self._state = AutoLoopState.STOPPED
        self._manage_thread: Optional[threading.Thread] = None
        self._workers: list[threading.Thread] = []
        self._options: dict = {}
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

        self._started_at: float = 0.0
        self._registered_ok = 0
        self._registered_waitlist = 0
        self._registered_fail = 0
        self._ip_switches = 0

        self._worker_status: dict[int, dict] = {}
        self._reservations: set[int] = set()
        self._last_message = ""
        self._subscribers: list[queue.Queue] = []

        self._proxy_pool: list[str] = []
        self._proxy_claims: dict[str, int] = {}
        self._pool_bad: set[str] = set()
        self._concurrency: int = 1
        self._max_per_ip: int = 6
        self._target_count: int = 0
        self._stop_on_reject: bool = True

    def start(self, options: dict) -> dict:
        with self._lock:
            if self._state in (AutoLoopState.RUNNING, AutoLoopState.PAUSED):
                return {"ok": False, "error": f"已经在运行中 (state={self._state})"}

            self._stop_event.clear()
            self._pause_event.clear()
            self._options = dict(options or {})
            self._state = AutoLoopState.RUNNING
            self._started_at = time.time()
            self._registered_ok = 0
            self._registered_waitlist = 0
            self._registered_fail = 0
            self._ip_switches = 0
            self._worker_status.clear()
            self._reservations.clear()
            self._proxy_claims.clear()
            self._pool_bad.clear()

            self._concurrency = max(1, min(20, int(self._options.get("concurrency") or 1)))
            self._max_per_ip = max(1, int(self._options.get("max_per_ip") or 6))
            self._target_count = max(0, int(self._options.get("target_count") or 0))
            self._stop_on_reject = bool(self._options.get("stop_on_reject", True))
            self._proxy_pool = _parse_proxy_pool(self._options.get("proxy_pool") or "")
            self._last_message = (
                f"批量调度已启动 (并发={self._concurrency}, "
                f"代理池={len(self._proxy_pool)}, max_per_ip={self._max_per_ip})"
            )

            self._manage_thread = threading.Thread(
                target=self._manage_loop, daemon=True, name="auto-loop-manage"
            )
            self._manage_thread.start()

        self._broadcast("state", self._snapshot())
        return {
            "ok": True,
            "state": self._state,
            "concurrency": self._concurrency,
            "proxy_pool_size": len(self._proxy_pool),
            "max_per_ip": self._max_per_ip,
            "target_count": self._target_count,
        }

    def pause(self) -> dict:
        with self._lock:
            if self._state != AutoLoopState.RUNNING:
                return {"ok": False, "error": f"当前状态={self._state}，无法暂停"}
            self._pause_event.set()
            self._state = AutoLoopState.PAUSED
            self._last_message = "已请求暂停（当前执行中的账号跑完后生效）"
        self._broadcast("state", self._snapshot())
        return {"ok": True, "state": self._state}

    def resume(self) -> dict:
        with self._lock:
            if self._state != AutoLoopState.PAUSED:
                return {"ok": False, "error": f"当前状态={self._state}，无法恢复"}
            # 恢复时清空内存坏代理表，允许用户修复代理后继续使用
            self._pool_bad.clear()
            self._pause_event.clear()
            self._state = AutoLoopState.RUNNING
            self._last_message = "批量任务已恢复运行"
        self._broadcast("state", self._snapshot())
        return {"ok": True, "state": self._state}

    def stop(self) -> dict:
        with self._lock:
            if self._state == AutoLoopState.STOPPED:
                return {"ok": False, "error": "当前未在运行"}
            self._stop_event.set()
            self._pause_event.clear()
            self._last_message = "已请求停止（等待当前 worker 收尾）"
        self._broadcast("state", self._snapshot())
        return {"ok": True}

    def status(self) -> dict:
        return self._snapshot()

    def subscribe(self) -> queue.Queue:
        return events.subscribe(self)

    def unsubscribe(self, q: queue.Queue):
        events.unsubscribe(self, q)

    # ──────────────────────── Sticky 代理调度 ────────────────────────

    def _pick_proxy(self, *, current: Optional[str] = None, avoid: Optional[str] = None) -> str:
        """对齐 protocol/musepy/runner.py 的独占 sticky 代理选择逻辑。"""
        return proxy_pool.pick_proxy(self, current=current, avoid=avoid)

    def _release_proxy(self, line: Optional[str]) -> None:
        proxy_pool.release_proxy(self, line)

    # ──────────────────────── 状态与通知 ────────────────────────

    def _snapshot(self) -> dict:
        return events.snapshot(self, db)

    def _broadcast(self, kind: str, data):
        events.broadcast(self, kind, data)

    def _trigger_pause_alert(self, reason: str):
        should_emit = False
        with self._lock:
            if self._state == AutoLoopState.RUNNING:
                self._pause_event.set()
                self._state = AutoLoopState.PAUSED
                self._last_message = reason
                should_emit = True
        if should_emit:
            logger.warning(f"[auto_loop] 触发停批保护暂停: {reason}")
            self._broadcast("circuit_break", {"reason": reason})
            self._broadcast("state", self._snapshot())

    def _check_target_reached(self) -> bool:
        with self._lock:
            if self._target_count and self._registered_ok >= self._target_count:
                if not self._stop_event.is_set():
                    self._stop_event.set()
                    self._last_message = (
                        f"🎯 已达成目标 {self._target_count} 个账号，自动停止 "
                        f"(成功 {self._registered_ok} / 受限 {self._registered_waitlist} / 失败 {self._registered_fail})"
                    )
                    logger.info(self._last_message)
                return True
        return False

    # ──────────────────────── 主控与 Worker 循环 ────────────────────────

    def _manage_loop(self):
        try:
            workers = []
            for wid in range(self._concurrency):
                t = threading.Thread(
                    target=self._worker_loop,
                    args=(wid,),
                    daemon=True,
                    name=f"auto-loop-worker-{wid}",
                )
                t.start()
                workers.append(t)
                time.sleep(0.6)
            self._workers = workers
            for t in workers:
                t.join()
        except Exception as exc:
            logger.exception(f"manage_loop 异常: {exc}")
        finally:
            with self._lock:
                self._state = AutoLoopState.STOPPED
                self._worker_status.clear()
                self._proxy_claims.clear()
                self._last_message = (
                    f"已结束 (成功 {self._registered_ok} / 地区受限 {self._registered_waitlist} "
                    f"/ 失败 {self._registered_fail} / 换IP {self._ip_switches} 次)"
                )
            try:
                self._broadcast("state", self._snapshot())
            finally:
                db.close_thread_connections()

    def _worker_loop(self, worker_id: int):
        return worker.run_worker(self, worker_id, db=db, registrar=registrar,
                                 get_provider_class=get_provider_class, logger=logger)

    def _wait_run_finish(self, run_id: str, timeout: int = 900) -> dict:
        return worker.wait_run_finish(self, run_id, timeout, db=db)


CONTROLLER = AutoLoopController()
