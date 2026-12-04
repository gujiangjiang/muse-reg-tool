"""Registration result and its original persisted representation."""
from dataclasses import dataclass, field


@dataclass
class MuseRegisterResult:
    email: str = ""
    account_id: str = ""              # frl_account_id
    access_token: str = ""            # frl_access_token
    session_token: str = ""           # hatch_sess Cookie
    cookie_header: str = ""           # hatch_sess=<value>
    csrf_token: str = ""
    device_id: str = ""               # vm_id
    status: str = "pending"           # redeemed | activated | registered_pending_redemption | registered_waitlist | registered_unactivated
    stage: str = "initialized"
    registered: bool = False
    is_live: bool = False
    own_code: str = ""
    own_code_status: str = ""         # available | pending | skipped
    used_invite_code: str = ""
    redeem_reason: str = ""
    first_name: str = ""
    last_name: str = ""
    date_of_birth: str = ""
    resolved_destination: str = ""
    disclosure_version: str = ""
    ip: str = ""
    last_error: str = ""
    extra: dict = field(default_factory=dict)

    def to_db_dict(self) -> dict:
        hatch_sess = self.session_token or ""
        return {
            "email": self.email,
            "password": "",
            "account_id": self.account_id,
            "access_token": self.access_token,
            "session_token": hatch_sess,
            "refresh_token": "",
            "id_token": "",
            "device_id": self.device_id,
            "csrf_token": self.csrf_token,
            "cookie_header": f"hatch_sess={hatch_sess}" if hatch_sess else "",
            "status": self.status,
            "stage": self.stage,
            "own_code": self.own_code,
            "used_invite_code": self.used_invite_code,
            "ip": self.ip,
            "registered": self.registered,
            "is_live": self.is_live,
            "own_code_status": self.own_code_status,
            "redeem_reason": self.redeem_reason,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "date_of_birth": self.date_of_birth,
            "resolved_destination": self.resolved_destination,
            "disclosure_version": self.disclosure_version,
            "last_error": self.last_error,
        }
