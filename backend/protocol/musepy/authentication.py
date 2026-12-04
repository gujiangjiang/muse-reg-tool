"""Native 认证操作，复用 MuseClient 持有的会话、CSRF 和认证状态。

协议实现来源同 musepy.client：duwqijlk/muse-protocol。
"""
import json
import logging
import re

from .errors import MuseAuthError, MuseError
from .headers import BASE, HEADERS_JSON, TOS_VERSION

logger = logging.getLogger("muse.client")


def parse_two_factor_methods(data):
    """遵循原站 two_factor_methods 契约，只接收可输入验证码的方式。"""
    methods = data.get("two_factor_methods")
    if not isinstance(methods, list):
        return []
    supported = {"TOTP", "SMS", "RECOVERY_CODES", "ADMIN_CODES"}
    result = []
    for item in methods[:20]:
        if not isinstance(item, dict):
            continue
        method_id, label = item.get("method_id"), item.get("label")
        length, method_type = item.get("code_length"), item.get("method_type")
        if (isinstance(method_type, str) and method_type in supported and isinstance(method_id, str) and method_id
                and isinstance(label, str) and label
                and type(length) is int and 1 <= length <= 16):
            result.append({"method_id": method_id, "method_type": method_type,
                           "label": label, "code_length": length})
    return result


def _auth_headers(self):
    extra = {}
    if self.csrf:
        extra["X-Hatch-CSRF-Token"] = self.csrf
        extra["X-Hatch-Waterfall-Id"] = self.waterfall_id
        extra["X-Hatch-Caa-Reg-Entry-Point"] = "login_home"
    return self._h(HEADERS_JSON, extra)


def send_otp(self, email, region=None):
    body = {"contact_point": email}
    if region is None and self.raw_lang.lower().startswith("ja"):
        region = "JP"
    if region:
        body["region"] = region
    r = self.s.post(
        BASE + "/api/auth/native/send-otp",
        impersonate=self.fp,
        headers=self._auth_headers(),
        data=json.dumps(body, separators=(",", ":")),
    )
    if r.status_code not in (200, 201):
        raise MuseError(f"send-otp {r.status_code}: {r.text[:120]}")
    return self._json(r)


def confirm_otp(self, code):
    """关键：supports_muse_link_transparency 必须为 true"""
    r = self.s.post(
        BASE + "/api/auth/native/confirm-otp",
        impersonate=self.fp,
        headers=self._auth_headers(),
        data=json.dumps({
            "otp_code": code,
            "remember_device": True,
            "supports_muse_link_transparency": True,
        }, separators=(",", ":")),
    )
    data = self._read_auth_response(r, "confirm-otp")
    logger.info(
        "confirm-otp 返回字段: state=%s, requires_name=%s, keys=%s",
        data.get("registration_state"), data.get("requires_name"), list(data.keys()),
    )
    self._update_auth_state(data)
    return data


def _read_auth_response(self, response, operation):
    data = self._json(response)
    if not isinstance(data, dict):
        raise MuseAuthError(operation, response.status_code, "invalidResponse")
    if response.status_code not in (200, 201, 204):
        error_type = data.get("type")
        if not isinstance(error_type, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,80}", error_type):
            error_type = "authenticationFailed"
        # 不记录响应正文，避免服务端回显验证码等敏感输入。
        raise MuseAuthError(operation, response.status_code, error_type)
    return data


def _update_auth_state(self, data):
    if "requires_name" in data:
        self.requires_name = bool(data.get("requires_name"))
    tos = data.get("tos")
    if (isinstance(tos, dict) and isinstance(tos.get("content_version"), str)
            and tos["content_version"].strip()):
        self.tos_content_version = tos["content_version"]


def send_two_factor_code(self, method_id):
    r = self.s.post(
        BASE + "/api/auth/native/two-factor-send-code",
        impersonate=self.fp,
        headers=self._auth_headers(),
        data=json.dumps({"method_id": method_id}, separators=(",", ":")),
    )
    return self._read_auth_response(r, "two-factor-send-code")


def confirm_two_factor(self, method_id, code):
    r = self.s.post(
        BASE + "/api/auth/native/two-factor",
        impersonate=self.fp,
        headers=self._auth_headers(),
        data=json.dumps({"method_id": method_id, "code": code, "remember_device": True},
                        separators=(",", ":")),
    )
    data = self._read_auth_response(r, "two-factor")
    self._update_auth_state(data)
    return data


def register_completion(self, date_of_birth, first_name, last_name, remember_device=True):
    body = {"date_of_birth": date_of_birth}
    if self.requires_name:
        body["first_name"] = first_name
        body["last_name"] = last_name
    body["tos_content_version"] = self.tos_content_version or TOS_VERSION
    body["remember_device"] = remember_device
    r = self.s.post(
        BASE + "/api/auth/native/register-completion",
        impersonate=self.fp,
        headers=self._auth_headers(),
        data=json.dumps(body, ensure_ascii=False, separators=(",", ":")),
    )
    if r.status_code != 200:
        raise MuseError(f"register-completion {r.status_code}: {r.text[:200]}")
    data = self._json(r)
    self.account_id = (data.get("auth_meta_session") or {}).get("frl_account_id")
    return data
