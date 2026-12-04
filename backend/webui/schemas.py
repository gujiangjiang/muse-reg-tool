"""Original WebUI request models and validation contracts."""
from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator
from backend.mail.validation import validate_email


class ImportReq(BaseModel):
    text: str = Field(..., description="每行一个邮箱凭证")
    kind: str = Field("", description="邮箱来源标识")


class SyncLocalIcloudReq(BaseModel):
    limit: int = Field(0, ge=0, description="最多同步多少个 unused 邮箱，0=全部")


class RegisterReq(BaseModel):
    email: Optional[str] = Field(None, description="留空 = 自动 claim 下一个 available")
    email_mode: Literal["pool", "custom"] = "pool"
    otp_mode: Literal["auto", "manual"] = "auto"
    manual_timeout: int = Field(300, ge=60, le=900)
    proxy: str = ""
    otp_timeout: int = Field(45, ge=15, le=300)
    lang: str = "ja"
    impersonate: str = "chrome142"
    first_name: str = ""
    last_name: str = ""
    date_of_birth: str = ""
    send_caa: bool = True
    send_falco: bool = True
    resolve_ip: bool = True
    redeem_mode: Literal["pool", "single", "none"] = "pool"
    invite_code: str = ""
    auto_pool_own_code: bool = True

    @model_validator(mode="after")
    def validate_single_invite(self):
        self.email = (self.email or "").strip().lower() or None
        if self.email:
            validate_email(self.email)
        if self.email_mode == "custom":
            if not self.email:
                raise ValueError("自定义邮箱模式下请填写邮箱地址")
            self.otp_mode = "manual"
        if self.redeem_mode == "single" and not self.invite_code.strip():
            raise ValueError("指定兑换模式下请填写邀请码")
        return self


class VerificationReq(BaseModel):
    request_id: str = Field(..., min_length=1, max_length=64)
    action: Literal["code", "select_method", "resend"] = "code"
    code: str = Field("", max_length=64)
    method_id: str = Field("", max_length=1024)


class AutoLoopStartReq(BaseModel):
    proxy: str = ""
    proxy_pool: str = ""
    concurrency: int = Field(3, ge=1, le=20)
    max_per_ip: int = Field(2, ge=1, le=50)
    otp_timeout: int = Field(120, ge=15, le=300)
    cool_down_seconds: float = Field(1.0, ge=0, le=120, allow_inf_nan=False)
    target_count: int = Field(0, ge=0, le=100000)
    lang: str = "ja"
    impersonate: str = "chrome142"
    send_caa: bool = True
    send_falco: bool = True
    resolve_ip: bool = True
    redeem_mode: Literal["pool", "none"] = "pool"
    auto_pool_own_code: bool = True
    stop_on_reject: bool = True


class InviteImportReq(BaseModel):
    text: str
    max_uses: int = Field(30, ge=1)


class InviteBulkDeleteReq(BaseModel):
    codes: Optional[list[str]] = None
    status: str = ""


class InviteResetReq(BaseModel):
    codes: Optional[list[str]] = None


class CheckLiveReq(BaseModel):
    emails: list[str]
    proxy: str = ""
    fetch_own_code: bool = True
    auto_pool_own_code: bool = False


class RedeemAccountReq(BaseModel):
    emails: list[str]
    redeem_mode: Literal["pool", "single"] = "pool"
    invite_code: str = ""
    proxy: str = ""
    auto_pool_own_code: bool = True

    @model_validator(mode="after")
    def validate_single_invite(self):
        if self.redeem_mode == "single" and not self.invite_code.strip():
            raise ValueError("指定兑换模式下请填写邀请码")
        return self


class BulkDeleteReq(BaseModel):
    status: Optional[str] = None
    emails: Optional[list[str]] = None


class BulkResetReq(BaseModel):
    emails: list[str]


class ProxyTestReq(BaseModel):
    proxies: list[str]
    timeout: int = Field(8, ge=1, le=60)
    test_url: str = "https://api.ipify.org?format=json"


class BulkDeleteRegisteredReq(BaseModel):
    emails: Optional[list[str]] = None
    all: bool = False


class ExportRegisteredReq(BaseModel):
    format: str
    emails: Optional[list[str]] = None
    all: bool = False


class SaveMailConfigReq(BaseModel):
    model_config = {"extra": "allow"}
    mail_source: Optional[str] = None
