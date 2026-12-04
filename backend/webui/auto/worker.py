"""批量 worker 的领取、执行等待、重试与收尾。

共享状态由传入的控制器持有；外部依赖从原入口注入，保留测试和集成注入边界。
"""
import time
from typing import Optional

from backend.mail.contracts import MailProviderError
from backend.network.proxy_cli import proxy_endpoint


def run_worker(self, worker_id: int, *, db, registrar, get_provider_class, logger):
    proxy_line: Optional[str] = None
    avoid_proxy: Optional[str] = None
    uses = 0
    retries = 0
    current_account: Optional[dict] = None
    active_run = False
    idle_round = 0

    try:
        while True:
            if self._stop_event.is_set():
                return

            if self._pause_event.is_set():
                if current_account is not None and current_account.get("pooled_claimed"):
                    db.release_unused(current_account["email"])
                    current_account = None
                    retries = 0
                    with self._lock:
                        self._reservations.discard(worker_id)
                while self._pause_event.is_set() and not self._stop_event.is_set():
                    time.sleep(0.4)
                if self._stop_event.is_set():
                    return

            mail_source = (current_account or {}).get("kind") or db.get_setting("mail_source", db.DEFAULT_MAIL_SOURCE)
            try:
                pooled = get_provider_class(mail_source).pooled
            except MailProviderError as exc:
                self._trigger_pause_alert(str(exc))
                return

            if current_account is None:
                with self._lock:
                    if self._stop_event.is_set():
                        return
                    if self._target_count and (
                        self._registered_ok + len(self._reservations) >= self._target_count
                    ):
                        return
                    self._reservations.add(worker_id)

                if pooled:
                    acc = db.claim_next(kind=mail_source)
                    if acc:
                        acc["pooled_claimed"] = True
                else:
                    acc = {
                        "email": f"{mail_source}_{int(time.time()*1000)}_{worker_id}@placeholder.local",
                        "password": "", "client_id": "", "refresh_token": "", "relay_url": "",
                        "kind": mail_source, "pooled_claimed": False,
                    }

                if not acc:
                    with self._lock:
                        self._reservations.discard(worker_id)
                    idle_round += 1
                    if idle_round == 1:
                        with self._lock:
                            self._last_message = f"worker-{worker_id}: 邮箱池已空，等待补充..."
                        self._broadcast("state", self._snapshot())
                    if idle_round >= 6:
                        logger.info(f"[worker-{worker_id}] 邮箱池无可用号，退出")
                        return
                    for _ in range(20):
                        if self._stop_event.is_set() or self._pause_event.is_set():
                            break
                        time.sleep(0.15)
                    continue

                idle_round = 0
                current_account = acc
                retries = 0

            if self._stop_event.is_set():
                return

            if proxy_line is None:
                proxy_line = self._pick_proxy(current=None, avoid=avoid_proxy)
                avoid_proxy = None

            run_options = dict(self._options)
            run_options["proxy"] = proxy_line or ""
            run_options["mail_source"] = mail_source

            try:
                run_id = registrar.start_registration(current_account, run_options)
                active_run = True
            except Exception as exc:
                logger.exception(f"[worker-{worker_id}] 启动注册异常: {exc}")
                if pooled:
                    db.release_unused(current_account["email"])
                current_account = None
                with self._lock:
                    self._reservations.discard(worker_id)
                time.sleep(1.5)
                continue

            with self._lock:
                self._worker_status[worker_id] = {
                    "email": current_account["email"], "run_id": run_id,
                    "proxy": proxy_line or "", "uses": uses, "started_at": time.time(),
                }
            self._broadcast("state", self._snapshot())
            self._broadcast("run_started", {
                "worker_id": worker_id, "email": current_account["email"],
                "run_id": run_id, "proxy": proxy_endpoint(proxy_line) or "直连",
            })

            run_row = self._wait_run_finish(run_id)
            active_run = False
            with self._lock:
                self._worker_status.pop(worker_id, None)

            st = run_row.get("status") or "failed"
            cat = run_row.get("error_category") or ""
            stage = run_row.get("stage") or ""
            err = run_row.get("error") or ""
            real_email = run_row.get("email") or current_account["email"]

            if st == "done":
                with self._lock:
                    self._registered_ok += 1
                    self._reservations.discard(worker_id)
                    self._last_message = (
                        f"成功 {self._registered_ok} / 受限 {self._registered_waitlist} / 失败 {self._registered_fail}"
                    )
                uses += 1
                current_account = None
                retries = 0
                self._broadcast("run_finished", {
                    "worker_id": worker_id, "email": real_email, "run_id": run_id,
                    "ok": True, "category": cat,
                })
                if cat == "pending_redemption" and self._stop_on_reject:
                    self._trigger_pause_alert(
                        f"账号 {real_email} 已激活保留，但邀请码未完成兑换 ({err})；已自动暂停以便补充邀请码"
                    )
                if self._check_target_reached():
                    self._broadcast("state", self._snapshot())
                    return
                if self._proxy_pool and uses >= self._max_per_ip and not self._stop_event.is_set():
                    self._release_proxy(proxy_line)
                    with self._lock:
                        self._ip_switches += 1
                    avoid_proxy = proxy_line
                    proxy_line = None
                    uses = 0

            elif cat == "pre_send_network" and retries < 3 and len(self._proxy_pool) > 1:
                retries += 1
                bad_px = proxy_line
                self._release_proxy(bad_px)
                with self._lock:
                    if bad_px:
                        self._pool_bad.add(bad_px)
                    self._ip_switches += 1
                    self._last_message = f"worker-{worker_id}: 发码前网络异常，换代理重试 ({retries}/3) -> {real_email}"
                proxy_line = None
                uses = 0
                if pooled:
                    reclaimed = db.claim_account(current_account["email"])
                    if reclaimed:
                        reclaimed["pooled_claimed"] = True
                        current_account = reclaimed
                    else:
                        current_account = None
                        with self._lock:
                            self._reservations.discard(worker_id)
                self._broadcast("state", self._snapshot())
                continue

            elif cat == "region_waitlist":
                with self._lock:
                    self._registered_waitlist += 1
                    self._reservations.discard(worker_id)
                current_account = None
                retries = 0
                self._broadcast("run_finished", {
                    "worker_id": worker_id, "email": real_email, "run_id": run_id,
                    "ok": False, "category": "region_waitlist",
                })
                if self._stop_on_reject:
                    self._trigger_pause_alert(
                        f"触发地区受限 waitlist（账号 {real_email} 已入库保留）！请切换日本 (JP) 节点后点「恢复」"
                    )

            else:
                if cat == "pre_send_network" and pooled and current_account:
                    if not self._stop_on_reject:
                        db.mark_failed(current_account["email"], f"[pre_send_network] 代理重试耗尽: {err}")
                with self._lock:
                    self._registered_fail += 1
                    self._reservations.discard(worker_id)
                    self._last_message = f"最近失败 [{stage}]: {err[:80]}"
                current_account = None
                retries = 0
                self._broadcast("run_finished", {
                    "worker_id": worker_id, "email": real_email, "run_id": run_id,
                    "ok": False, "category": cat,
                })
                if self._stop_on_reject:
                    self._trigger_pause_alert(
                        f"停批保护已触发 [{stage}/{cat}]: {err[:120]}（检查环境后可点「恢复」继续）"
                    )

            self._broadcast("state", self._snapshot())
            cool_down = float(self._options.get("cool_down_seconds") or 0)
            if cool_down > 0:
                for _ in range(int(cool_down * 10)):
                    if self._stop_event.is_set() or self._pause_event.is_set():
                        break
                    time.sleep(0.1)
    finally:
        if not active_run and current_account is not None and current_account.get("pooled_claimed"):
            db.release_unused(current_account["email"])
        with self._lock:
            self._reservations.discard(worker_id)
        self._release_proxy(proxy_line)
        db.close_thread_connections()


def wait_run_finish(owner, run_id: str, timeout: int, *, db) -> dict:
    deadline = time.time() + timeout
    warned = False
    while True:
        row = db.get_run(run_id)
        if row and row.get("status") in ("done", "failed"):
            return row
        if not warned and time.time() >= deadline:
            warned = True
            owner._trigger_pause_alert(f"任务 {run_id} 等待超过 {timeout}s，已停止领取并继续跟踪在途任务")
        time.sleep(0.6)
