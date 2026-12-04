"""Existing-account live checks and redemption maintenance."""
from typing import Optional
from backend.protocol.musepy.client import MuseClient


def check_account_live(
    cred: dict,
    *,
    proxy: Optional[str] = None,
    impersonate: str = "chrome142",
    lang: str = "ja",
    fetch_own_code: bool = True,
    client_factory=None,
) -> dict:
    """用已存 hatch_sess 检测账号存活/Hatch 权限，并可顺带取回 own_code。"""
    sess_val = (cred.get("session_token") or "").strip()
    if not sess_val:
        return {"status": "no_session", "label": "无会话Cookie"}

    client = (client_factory or MuseClient)(proxy=proxy, impersonate=impersonate, lang=lang, timeout=45)
    try:
        client.set_session_cookie(sess_val)
        resp = client.invite()
        if resp.status_code == 200:
            data = client._json(resp)
            own = (
                data.get("code")
                or data.get("inviteCode")
                or (cred.get("own_code") or "").strip()
            )
            if not own and fetch_own_code and cred.get("status") == "redeemed":
                try:
                    own = client.scratch_code() or ""
                except Exception:
                    own = ""
            return {
                "status": "live",
                "label": "活号 (200)",
                "own_code": own or "",
            }
        if resp.status_code == 401:
            return {"status": "token_invalid", "label": "会话失效 (401)"}
        if resp.status_code == 403:
            return {"status": "forbidden", "label": "无Hatch权限 (403)"}
        return {"status": "error", "label": f"HTTP {resp.status_code}"}
    finally:
        client.close()


def redeem_registered_account(
    cred: dict,
    invite_code: str,
    *,
    proxy: Optional[str] = None,
    impersonate: str = "chrome142",
    lang: str = "ja",
    client_factory=None,
) -> dict:
    """对已注册（含未激活或已激活）的账号补跑会话引导 + accept_tos + wake_vm + redeem + scratch_code。"""
    sess_val = (cred.get("session_token") or "").strip()
    access_token = (cred.get("access_token") or "").strip()
    if not sess_val and not access_token:
        return {"ok": False, "reason": "no_session_cookie"}
    code = (invite_code or "").strip()
    if not code:
        return {"ok": False, "reason": "empty_invite_code"}

    client = (client_factory or MuseClient)(proxy=proxy, impersonate=impersonate, lang=lang, timeout=60)
    try:
        if sess_val:
            client.set_session_cookie(sess_val)
        cur_status = (cred.get("status") or "").strip()
        if access_token and (cur_status in ("registered_unactivated", "registered_waitlist", "") or not sess_val):
            onboarding = client.activate_session(access_token)
            client.accept_tos(onboarding)
        # 协议要求：兑换前必须调 wake_vm，否则有效码也会误报 invalid
        vm_id = client.wake_vm()
        client.stateful_sharing()
        ok, reason = client.redeem(code)
        own = ""
        if ok or reason == "already_redeemed":
            own = client.scratch_code() or ""
        new_sess = client.session_cookie("hatch_sess") or sess_val
        return {
            "ok": bool(ok or reason == "already_redeemed"),
            "reason": reason,
            "own_code": own,
            "vm_id": vm_id or "",
            "session_token": new_sess,
        }
    finally:
        client.close()
