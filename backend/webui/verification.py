"""单次任务的人工验证通道；验证码只在线程间短暂传递，不写数据库或日志。"""
from __future__ import annotations

import re
import threading
import time
import uuid
from copy import deepcopy
from typing import Callable


class VerificationConflict(ValueError):
    """提示已过期、重复提交或当前任务不接受该操作。"""


class VerificationCancelled(Exception):
    pass


class RunVerification:
    def __init__(self, emit: Callable[[str, dict], None]):
        self._condition = threading.Condition()
        self._emit = emit
        self._pending = None
        self._response = None
        self._cancelled = False
        self._deadline = 0.0

    def snapshot(self) -> dict | None:
        with self._condition:
            if self._pending is None or self._response is not None or self._cancelled or time.monotonic() >= self._deadline:
                return None
            return deepcopy(self._pending)

    def request(self, kind: str, details: dict) -> dict:
        timeout = float(details["timeout"])
        with self._condition:
            if self._cancelled:
                raise VerificationCancelled()
            self._deadline = time.monotonic() + timeout
            self._response = None
            self._pending = {
                **{k: v for k, v in details.items() if k != "timeout"},
                "kind": kind,
                "request_id": uuid.uuid4().hex,
                "expires_at": time.time() + timeout,
            }
            self._emit("verification_required", deepcopy(self._pending))
            try:
                ready = self._condition.wait_for(
                    lambda: self._response is not None or self._cancelled,
                    timeout=timeout,
                )
                if self._cancelled:
                    raise VerificationCancelled()
                if not ready:
                    raise TimeoutError("等待人工验证超时")
                return self._response
            finally:
                self._pending = None
                self._response = None
                self._emit("verification_cleared", {})

    def submit(self, request_id: str, action: str, *, code: str = "", method_id: str = "") -> None:
        with self._condition:
            prompt = self._pending
            if (prompt is None or prompt["request_id"] != request_id
                    or self._response is not None or self._cancelled
                    or time.monotonic() >= self._deadline):
                raise VerificationConflict("验证提示已更新或已过期，请刷新任务状态后重试")
            if action == "select_method":
                if prompt["kind"] != "two_factor_method" or method_id not in {
                    method["method_id"] for method in prompt.get("methods", [])
                }:
                    raise ValueError("请选择当前账号支持的二次认证方式")
                response = {"action": action, "method_id": method_id}
            elif action == "resend":
                if not prompt.get("can_resend"):
                    raise VerificationConflict("当前验证不支持重发验证码")
                if time.time() < prompt.get("resend_available_at", 0):
                    raise VerificationConflict("请等待重发冷却时间结束")
                response = {"action": action}
            elif action == "code" and prompt["kind"] != "two_factor_method":
                code = re.sub(r"\s", "", code)
                length = prompt.get("code_length", 6)
                pattern = r"[0-9]+" if prompt.get("numeric", True) else r"[A-Za-z0-9-]+"
                if len(code) != length or re.fullmatch(pattern, code) is None:
                    suffix = "位数字" if prompt.get("numeric", True) else "位认证码"
                    raise ValueError(f"请输入 {length} {suffix}")
                response = {"action": action, "code": code}
            else:
                raise ValueError("当前验证不接受该操作")
            self._response = response
            self._condition.notify_all()

    def cancel(self) -> None:
        with self._condition:
            if self._pending is None or self._response is not None:
                raise VerificationConflict("当前没有等待中的人工验证")
            self._cancelled = True
            self._condition.notify_all()
