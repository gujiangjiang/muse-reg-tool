"""Muse 注册任务执行器：连接 WebUI SSE 实时日志流、SQLite 存储与 MuseFlow 协议核心。"""
from __future__ import annotations

import json
import logging
import queue
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import Optional

from backend.registration.flow import MuseFlow, MuseFlowError, MuseRegisterResult  # noqa: E402
from backend.mail.providers import (  # noqa: E402
    MailProviderError,
    create_mail_provider,
    get_provider_class,
)

from . import db  # noqa: E402
from .verification import RunVerification, VerificationCancelled, VerificationConflict
from .streams import RunEvents
from .task_logging import TaskLogHandler
from .registration_outcomes import RegistrationOutcomes
from backend.mail.contracts import close_provider
from backend.paths import log_directory  # noqa: E402

_run_queues: dict[str, queue.Queue] = {}
_run_verifications: dict[str, RunVerification] = {}
_finished_queues: dict[str, float] = {}
_lock = threading.Lock()
_current_run = threading.local()

LOG_DIR = log_directory()
LOG_DIR.mkdir(parents=True, exist_ok=True)


def _queue_message(run_id: str, message) -> None:
    q = _run_queues.get(run_id)
    if q is None:
        return
    try:
        q.put_nowait(message)
    except queue.Full:
        try:
            q.get_nowait()
        except queue.Empty:
            pass
        try:
            q.put_nowait(message)
        except queue.Full:
            pass


class QueueLogHandler(TaskLogHandler):
    """线程隔离的日志采集器：只捕获当前 run 线程产生的日志写入文件与 SSE 队列。"""

    def __init__(self, run_id: str, log_file: Path):
        super().__init__(run_id, log_file,
                         current_run=lambda: getattr(_current_run, "run_id", None),
                         emit=lambda rid, message: _queue_message(rid, message))


def _emit_status(run_id: str, kind: str, payload: dict | str = ""):
    q = _run_queues.get(run_id)
    if q is None:
        return
    body = dict(payload) if isinstance(payload, dict) else {"message": str(payload)}
    if kind == "verification_required":
        body = {"verification": body}
    body["kind"] = kind
    _queue_message(run_id, "__EVENT__:" + json.dumps(body, ensure_ascii=False))


def _do_register(
    run_id: str,
    account: dict,
    options: dict,
    log_file: Path,
):
    _current_run.run_id = run_id

    handler = None
    root_logger = logging.getLogger()

    log = logging.getLogger("registrar")
    email = account["email"]
    custom_email = options.get("email_mode") == "custom"
    manual_otp = custom_email or options.get("otp_mode") == "manual"
    is_pooled = False
    outcomes = RegistrationOutcomes(run_id, email, pooled=False, db=db, emit_status=_emit_status, log=log)

    flow: Optional[MuseFlow] = None
    mail = None
    try:
        mail_source = options.get("mail_source") or db.get_setting("mail_source", db.DEFAULT_MAIL_SOURCE)
        is_pooled = not custom_email and get_provider_class(mail_source).pooled
        outcomes.pooled = is_pooled
        handler = QueueLogHandler(run_id, log_file)
        handler.setLevel(logging.INFO)
        root_logger.addHandler(handler)
        if root_logger.level > logging.INFO or root_logger.level == 0:
            root_logger.setLevel(logging.INFO)
        settings = options.get("mail_settings")
        if settings is None:
            settings = db.get_mail_settings()
        mail = None if manual_otp else create_mail_provider(mail_source, settings, account)
        log.info(f"[register] 邮箱来源: {'自定义邮箱' if custom_email else mail_source}，"
                 f"验证码: {'手动输入' if manual_otp else '自动读取'}")

        auto_pool_own = bool(options.get("auto_pool_own_code", True))

        def _on_phase(stage: str, info: dict) -> None:
            _emit_status(run_id, "phase", {
                "phase": stage,
                "email": info.get("email") or email,
                "message": info.get("message") or "",
            })

        def _on_early_save(res: MuseRegisterResult) -> None:
            db.save_registered(res.to_db_dict())
            log.info(f"[register] 账号核心凭证已早落盘: {res.email}")

        def _on_own_code(own_code: str, owner_email: str) -> None:
            if auto_pool_own and own_code:
                added = db.import_invite_codes([own_code], max_uses=30, source=f"auto:{owner_email}")
                if added.get("inserted"):
                    log.info(f"[register] ✨ 自有邀请码 {own_code} 已自动回流至邀请码池 (可用 30 次)")

        def _request_verification(kind: str, details: dict) -> dict:
            try:
                return _run_verifications[run_id].request(kind, details)
            except VerificationCancelled as exc:
                raise MuseFlowError("已取消人工验证", stage=flow.result.stage,
                                    category="cancelled", registered=flow.result.registered) from exc

        flow = MuseFlow(
            proxy=options.get("proxy"),
            impersonate=options.get("impersonate") or "chrome142",
            lang=options.get("lang") or "ja",
            otp_timeout=int(options.get("otp_timeout") or 45),
            manual_otp=manual_otp,
            manual_timeout=int(options.get("manual_timeout") or 300),
            request_verification=_request_verification if options.get("interactive") else None,
            first_name=options.get("first_name") or "",
            last_name=options.get("last_name") or "",
            date_of_birth=options.get("date_of_birth") or "",
            send_caa=bool(options.get("send_caa", True)),
            send_falco=bool(options.get("send_falco", True)),
            resolve_ip=bool(options.get("resolve_ip", True)),
            redeem_mode=options.get("redeem_mode") or "pool",
            invite_code=options.get("invite_code") or "",
            on_phase=_on_phase,
            on_early_save=_on_early_save,
            claim_pool_code=db.claim_invite_code,
            finish_pool_code=db.finish_invite_code,
            on_own_code=_on_own_code,
        )

        _emit_status(run_id, "phase", {"phase": "starting", "email": email})
        log.info(f"[register] 开始 Muse 注册流程: {email}")

        result = flow.run_register(email=email) if manual_otp else flow.run_register(mail)
        outcomes.success(result)

    except MuseFlowError as exc:
        outcomes.flow_error(flow, exc)

    except MailProviderError as exc:
        outcomes.mail_error(exc)

    except Exception as exc:
        outcomes.unexpected_error(flow, exc)

    finally:
        close_provider(mail)
        with _lock:
            _run_verifications.pop(run_id, None)
            _finished_queues[run_id] = time.monotonic()
        try:
            if handler is not None:
                root_logger.removeHandler(handler)
                handler.close()
        except Exception:
            pass
        _queue_message(run_id, None)
        _current_run.run_id = None
        db.close_thread_connections()


def start_registration(account: dict, options: dict) -> str:
    options = dict(options)
    run_id = uuid.uuid4().hex[:12]
    log_file = LOG_DIR / f"{run_id}.log"
    created = False
    try:
        if options.get("email_mode") != "custom":
            options["mail_source"] = options.get("mail_source") or account.get("kind") or db.get_setting("mail_source", db.DEFAULT_MAIL_SOURCE)
            options.setdefault("mail_settings", db.get_mail_settings())
        db.create_run(run_id, account["email"], str(log_file))
        created = True

        q = RunEvents(maxsize=2500)
        with _lock:
            # 允许刷新后继续订阅，同时限制无人订阅的已结束任务占用内存。
            completed = sorted(_finished_queues, key=_finished_queues.get, reverse=True)
            for index, old_run_id in enumerate(completed):
                if index >= 100 or time.monotonic() - _finished_queues[old_run_id] > 900:
                    _finished_queues.pop(old_run_id, None)
                    _run_queues.pop(old_run_id, None)
            _run_queues[run_id] = q
            if options.get("interactive"):
                _run_verifications[run_id] = RunVerification(
                    lambda kind, payload: _emit_status(run_id, kind, payload)
                )

        th = threading.Thread(
            target=_do_register,
            args=(run_id, account, options, log_file),
            daemon=True,
            name=f"register-{run_id}",
        )
        th.start()
    except Exception:
        with _lock:
            _run_queues.pop(run_id, None)
            _run_verifications.pop(run_id, None)
            _finished_queues.pop(run_id, None)
        if options.get("email_mode") != "custom" and account.get("kind") != "manual":
            db.release_unused(account["email"])
        if created:
            db.finish_run(run_id, "failed", "任务线程启动失败", category="unknown", stage="initialized")
        raise
    return run_id


def get_run_queue(run_id: str) -> Optional[queue.Queue]:
    return _run_queues.get(run_id)


def remove_run_queue(run_id: str) -> None:
    with _lock:
        _run_queues.pop(run_id, None)
        _finished_queues.pop(run_id, None)


def get_verification(run_id: str) -> Optional[RunVerification]:
    with _lock:
        return _run_verifications.get(run_id)
