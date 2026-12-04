"""Hatch 权限、VM 与邀请码操作；复用调用者的认证会话。

协议实现来源同 musepy.client：duwqijlk/muse-protocol。
"""
import json
import re

from .headers import BASE, HEADERS_GET, HEADERS_HTML, HEADERS_JSON


def invite(self):
    return self.s.get(
        BASE + "/api/hatch/invite",
        impersonate=self.fp,
        headers=self._h(HEADERS_GET),
    )


def is_live(self):
    try:
        return self.invite().status_code == 200
    except Exception:
        return False


def wake_vm(self, uuid_factory):
    r = self.s.get(
        BASE + "/?aymh_complete=1",
        impersonate=self.fp,
        headers=self._h(HEADERS_HTML, {"sec-fetch-site": "same-origin", "referer": BASE + "/"}),
    )
    m = re.search(r'vmId[\\"]*:[\\"]*([0-9a-fA-F-]{36})', r.text)
    if not m:
        return None
    vm_id = m.group(1)
    self.s.post(
        BASE + "/api/hatch/vm/wake",
        impersonate=self.fp,
        headers=self._h(HEADERS_JSON),
        data=json.dumps({
            "vm_id": vm_id,
            "retry_count": 0,
            "connect_attempt_id": uuid_factory(),
            "wake_trigger": "mount",
            "open_id": uuid_factory(),
            "away_ms": 0,
        }, separators=(",", ":")),
    )
    return vm_id


def stateful_sharing(self):
    return self.s.post(
        BASE + "/api/hatch/stateful-sharing",
        impersonate=self.fp,
        headers=self._h(HEADERS_JSON),
        data="",
    )


def redeem(self, code):
    r = self.s.post(
        BASE + "/api/hatch/invite-code/redeem",
        impersonate=self.fp,
        headers=self._h(HEADERS_JSON),
        data=json.dumps({"code": code, "supportsRedemptionStatus": True}, separators=(",", ":")),
    )
    data = self._json(r)
    if r.status_code == 200 and isinstance(data, dict) and data.get("success") is True:
        return True, "redeemed"
    return False, (data.get("reason") if isinstance(data, dict) else None) or f"http-{r.status_code}"


def scratch_code(self):
    r = self.s.post(
        BASE + "/api/hatch/invite",
        impersonate=self.fp,
        headers=self._h(HEADERS_JSON),
        data="",
    )
    if r.status_code != 200:
        return None
    return self._json(r).get("code")
