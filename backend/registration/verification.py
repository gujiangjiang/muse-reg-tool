"""Interactive email and two-factor steps; state is owned by MuseFlow."""
import time
from .errors import MuseFlowError
from backend.protocol.musepy.client import MuseAuthError, parse_two_factor_methods


def _request_manual(self, kind: str, details: dict) -> dict:
    if self.request_verification is None:
        raise MuseFlowError("当前任务不支持人工验证，请从单次注册页面启动",
                            stage=self.result.stage, category="manual_verification_required")
    try:
        return self.request_verification(kind, details)
    except TimeoutError as exc:
        raise MuseFlowError("等待人工验证超时，请重新开始单次注册",
                            stage=self.result.stage, category="verification_timeout",
                            registered=self.result.registered) from exc


def _manual_email_verification(self, client, sent_at, *, message="") -> dict:
    deadline = time.monotonic() + self.manual_timeout
    attempts, resends = 0, 0
    while attempts < 3:
        self._phase("wait_otp", "等待手动输入邮箱验证码")
        response = self._request_manual("email_otp", {
            "email": self.result.email, "timeout": max(0, deadline - time.monotonic()),
            "message": message, "code_length": 6, "numeric": True,
            "can_resend": resends < 3, "resend_available_at": sent_at + 60,
        })
        if response["action"] == "resend":
            sent_at = time.time()
            client.send_otp(self.result.email)
            resends += 1
            message = "已重新发送验证码，请查看最新邮件"
            continue
        self._phase("confirm_otp", "校验手动输入的邮箱验证码")
        try:
            return client.confirm_otp(response["code"])
        except MuseAuthError as exc:
            if exc.error_type != "invalidCode":
                raise
            attempts += 1
            message = f"验证码错误或已失效，请重新输入（剩余 {3 - attempts} 次）"
    raise MuseFlowError("邮箱验证码连续 3 次验证失败", stage="confirm_otp", category="server_rejected")


def _two_factor_verification(self, client, data) -> dict:
    for _ in range(3):
        if data.get("registration_state") != "two_factor_required":
            return data
        self._phase("two_factor", "账号要求二次认证，等待选择认证方式")
        if self.request_verification is None:
            raise MuseFlowError("账号需要二次认证，请在单次注册页面手动验证",
                                stage="two_factor", category="two_factor_required")
        methods = parse_two_factor_methods(data)
        if not methods:
            raise MuseFlowError("服务端未提供可输入验证码的二次认证方式，请在原站完成验证",
                                stage="two_factor", category="two_factor_unsupported")
        deadline = time.monotonic() + self.manual_timeout
        if len(methods) == 1:
            method = methods[0]
        else:
            selection = self._request_manual("two_factor_method", {
                "email": self.result.email, "timeout": self.manual_timeout,
                "methods": methods, "message": "选择此账号的二次认证方式",
            })
            method = next(m for m in methods if m["method_id"] == selection["method_id"])
        is_sms = method["method_type"] == "SMS"
        sent_at, resends, attempts = 0, 0, 0
        if is_sms:
            client.send_two_factor_code(method["method_id"])
            sent_at = time.time()
        message = "短信已发送，请输入收到的验证码" if is_sms else "请输入此账号的二次认证码"
        while attempts < 3:
            response = self._request_manual("two_factor", {
                "email": self.result.email, "timeout": max(0, deadline - time.monotonic()),
                "method": method, "code_length": method["code_length"],
                "numeric": method["method_type"] in {"TOTP", "SMS"},
                "message": message, "can_resend": is_sms and resends < 3,
                "resend_available_at": sent_at + 60,
            })
            if response["action"] == "resend":
                client.send_two_factor_code(method["method_id"])
                sent_at = time.time()
                resends += 1
                message = "短信验证码已重新发送"
                continue
            try:
                data = client.confirm_two_factor(method["method_id"], response["code"])
                break
            except MuseAuthError as exc:
                if exc.error_type != "invalidCode":
                    raise
                attempts += 1
                message = f"二次认证码错误或已失效，请重新输入（剩余 {3 - attempts} 次）"
        else:
            raise MuseFlowError("二次认证码连续 3 次验证失败", stage="two_factor", category="server_rejected")
    if data.get("registration_state") == "two_factor_required":
        raise MuseFlowError("二次认证仍未完成，请在原站检查账号验证要求",
                            stage="two_factor", category="two_factor_required")
    return data
