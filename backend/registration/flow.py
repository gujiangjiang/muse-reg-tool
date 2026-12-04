"""
muse.ai 注册与邀请码兑换核心业务流（WebUI 引擎层）。

对接 musepy 协议客户端与 mail_providers 邮箱池，完整执行：
open_home → restart → send_otp → wait_otp → confirm_otp → register_completion
→ activate_session (Next Flight 动态披露 & 地区门判定) → accept_tos
→ wake_vm → stateful_sharing → is_live → (可选) redeem → scratch_code
"""
from __future__ import annotations

import logging
import random
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Optional

from curl_cffi import requests as cr

from backend.protocol.musepy import caa as _caa
from backend.protocol.musepy import falco as _falco
from backend.protocol.musepy.client import (
    MuseAuthError, MuseClient, MuseError, normalize_proxy, parse_two_factor_methods, random_dob,
)
from backend.core.persona import GIVEN_NAMES, SURNAMES
from backend.core.registration_policy import PRE_SEND_STAGES, TRANSPORT_MARKERS

logger = logging.getLogger("muse.flow")

# 在发出 OTP 邮件之前的阶段：此阶段发生网络错误零副作用，可安全释放邮箱并换代理重试
FLOW_PRE_SEND_STAGES = PRE_SEND_STAGES | {"ip_check"}


from backend.registration.errors import (
    MuseFlowError,
)


def is_transport_exception(exc: BaseException) -> bool:
    if isinstance(exc, ConnectionError):
        return True
    text = str(exc).lower()
    return any(m in text for m in TRANSPORT_MARKERS) or any(
        k in text for k in ("ssl", "tls", "socks", "proxy", "dns", "name resolution", "curl: (6)", "curl: (97)")
    )


def resolve_exit_ip(proxy: Optional[str], impersonate: str = "chrome142", timeout: int = 25) -> Optional[str]:
    """通过 api.ipify.org 查询当前代理出口 IP。"""
    px = normalize_proxy(proxy)
    s = cr.Session(
        impersonate=impersonate,
        proxies={"http": px, "https": px} if px else {"http": "", "https": ""},
        timeout=timeout,
    )
    s.trust_env = False
    try:
        r = s.get("https://api.ipify.org")
        if r.status_code != 200:
            return None
        ip = (r.text or "").strip()
        return ip if (ip.count(".") == 3 or ":" in ip) and len(ip) <= 64 else None
    finally:
        try:
            s.close()
        except Exception:
            pass


from backend.registration.models import (
    MuseRegisterResult,
)


class MuseFlow:
    """单账号端到端注册与兑换执行器。"""

    def __init__(
        self,
        *,
        proxy: Optional[str] = None,
        impersonate: str = "chrome142",
        lang: str = "ja",
        otp_timeout: int = 45,
        manual_otp: bool = False,
        manual_timeout: int = 300,
        request_verification: Optional[Callable[[str, dict], dict]] = None,
        first_name: str = "",
        last_name: str = "",
        date_of_birth: str = "",
        send_caa: bool = True,
        send_falco: bool = True,
        resolve_ip: bool = True,
        redeem_mode: str = "pool",   # "none" | "single" | "pool"
        invite_code: str = "",
        on_phase: Optional[Callable[[str, dict], None]] = None,
        on_early_save: Optional[Callable[[MuseRegisterResult], None]] = None,
        claim_pool_code: Optional[Callable[[], Optional[str]]] = None,
        finish_pool_code: Optional[Callable[[str, bool, str], None]] = None,
        on_own_code: Optional[Callable[[str, str], None]] = None,
    ):
        self.proxy = (proxy or "").strip() or None
        self.impersonate = (impersonate or "chrome142").strip()
        self.lang = (lang or "ja").strip()
        self.otp_timeout = max(15, int(otp_timeout or 45))
        self.manual_otp = manual_otp
        self.manual_timeout = manual_timeout
        self.request_verification = request_verification
        self.first_name = (first_name or "").strip() or random.choice(GIVEN_NAMES)
        self.last_name = (last_name or "").strip() or random.choice(SURNAMES)
        self.date_of_birth = (date_of_birth or "").strip() or random_dob()
        self.send_caa = bool(send_caa)
        self.send_falco = bool(send_falco)
        self.resolve_ip = bool(resolve_ip)
        self.redeem_mode = (redeem_mode or "none").strip().lower()
        self.invite_code = (invite_code or "").strip()

        self.on_phase = on_phase
        self.on_early_save = on_early_save
        self.claim_pool_code = claim_pool_code
        self.finish_pool_code = finish_pool_code
        self.on_own_code = on_own_code

        self.result = MuseRegisterResult(
            first_name=self.first_name,
            last_name=self.last_name,
            date_of_birth=self.date_of_birth,
        )

    def _phase(self, stage: str, msg: str = "") -> None:
        self.result.stage = stage
        if msg:
            logger.info(msg)
        if self.on_phase:
            try:
                self.on_phase(stage, {"email": self.result.email, "message": msg})
            except Exception:
                pass

    from backend.registration.verification import _request_manual as _request_manual

    from backend.registration.verification import _manual_email_verification as _manual_email_verification

    from backend.registration.verification import _two_factor_verification as _two_factor_verification

    def run_register(self, mail_provider=None, *, email: str = "") -> MuseRegisterResult:
        from .orchestrator import RegistrationOrchestrator
        return RegistrationOrchestrator(
            self, client_factory=MuseClient, resolve_exit_ip=resolve_exit_ip,
            is_transport=is_transport_exception, pre_send_stages=FLOW_PRE_SEND_STAGES,
            caa=_caa, falco=_falco,
        ).run(mail_provider, email=email)

    from backend.registration.redemption import _handle_redemption as _handle_redemption


from . import maintenance as _maintenance


def check_account_live(cred: dict, *, proxy: Optional[str] = None, impersonate: str = "chrome142",
                       lang: str = "ja", fetch_own_code: bool = True) -> dict:
    return _maintenance.check_account_live(cred, proxy=proxy, impersonate=impersonate, lang=lang,
                                          fetch_own_code=fetch_own_code, client_factory=MuseClient)


def redeem_registered_account(cred: dict, invite_code: str, *, proxy: Optional[str] = None,
                              impersonate: str = "chrome142", lang: str = "ja") -> dict:
    return _maintenance.redeem_registered_account(cred, invite_code, proxy=proxy, impersonate=impersonate,
                                                 lang=lang, client_factory=MuseClient)
