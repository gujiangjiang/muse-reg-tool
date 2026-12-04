"""Mailbox interfaces, errors and configuration metadata."""
from abc import ABC, abstractmethod
from typing import Any, Optional
from .validation import validate_email


class MailProviderError(Exception):
    """provider 统一异常。

    带 fatal 标志，替代 registrar.classify_error 里按字符串嗅探
    （"outlook imap account unusable" 之类硬编码文案，新 provider
    永远命中不了，会被误判成 unknown → 号被错误标记为永久失败）。

        fatal=True   号本身废了（凭证失效 / 被封 / 收件链路不可用）
                     → registrar 应 mark_failed
        fatal=False  环境/网络问题，号是无辜的
                     → registrar 应 release_unused 放回池子
    """

    def __init__(self, message: str, *, fatal: bool = False, kind: str = ""):
        super().__init__(message)
        self.fatal = fatal
        self.kind = kind


class ImportValidationError(Exception):
    """导入文本有非法行。

    带上每一行的行号和原因，让 WebUI 能精确告诉用户"第 3 行错在哪"。

    存在的理由：旧 db.parse_lines 用 `if len(parts) != 4: continue`
    静默丢弃非法行，用户看到的是"导入成功"但列表里少了几个号，
    完全无从排查。现在有一行错就整批拒绝，一个都不写库。
    """

    def __init__(self, errors: list[dict]):
        self.errors = errors
        head = "; ".join(
            f"第 {e.get('line')} 行: {e.get('error')}" for e in errors[:5]
        )
        if len(errors) > 5:
            head += f"; …另有 {len(errors) - 5} 行有问题"
        super().__init__(head or "导入内容无效")


class ConfigField:
    """一个配置项的元信息。

    provider 声明自己需要哪些配置，WebUI 据此自动渲染表单 ——
    加 provider 时前端一行都不用改。
    """

    def __init__(
        self,
        key: str,
        label: str,
        *,
        type: str = "text",          # text / password / number
        required: bool = True,
        placeholder: str = "",
        help: str = "",
    ):
        self.key = key
        self.label = label
        self.type = type
        self.required = required
        self.placeholder = placeholder
        self.help = help

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "type": self.type,
            "required": self.required,
            "placeholder": self.placeholder,
            "help": self.help,
        }


class MailProvider(ABC):
    """所有邮箱 provider 的基类。

    子类必须实现 create_mailbox() 和 wait_for_otp()，
    其余全部有默认实现，按需覆盖。
    """

    # ── 身份 ──────────────────────────────────────────────
    kind: str = "base"                   # 唯一标识，等于 db 里存的 mail_source
    display_name: str = "未命名"          # WebUI 下拉框显示名

    # ── 能力声明（详见模块 docstring）─────────────────────
    pooled: bool = False                 # 是否从号池 claim
    ephemeral: bool = False              # 地址是否每次新建

    # "OpenAI 说这个邮箱已经注册过了" 算不算失败。
    #   False（默认）想注册新号却撞上老号 → 这个号没用了，标记失败
    #   True          本来就是买的老号，走 passwordless_login 拿 token
    #                 才是正常流程，不该判失败
    accepts_existing_account: bool = False

    # ── 导入格式 ─────────────────────────────────────────
    line_segments: int = 0               # ---- 分隔的段数；0 = 不支持导入
    import_hint: str = ""                # WebUI 导入页的格式提示
    import_placeholder: str = ""         # 输入框 placeholder 示例

    # ── 配置项声明（WebUI 动态表单）───────────────────────
    config_fields: list[ConfigField] = []

    # ────────────────────────────────────────────────────
    #  必须实现
    # ────────────────────────────────────────────────────

    @abstractmethod
    def create_mailbox(self) -> str:
        """返回本次注册要用的邮箱地址。

        ephemeral=True  → 每次调用造一个新地址
        ephemeral=False → 返回已持有的固定地址
        """
        ...

    @abstractmethod
    def wait_for_otp(
        self,
        email_addr: str,
        timeout: int = 120,
        issued_after: Optional[float] = None,
    ) -> str:
        """阻塞等待 OTP，拿到返回 6 位码，超时抛 TimeoutError。

        issued_after 是防串号时间窗：只接受这个时间点之后到达的邮件，
        避免读到上一轮遗留的旧验证码。务必尊重这个参数。
        """
        ...

    # ────────────────────────────────────────────────────
    #  选做：非破坏性预读（省掉多余的一封验证码）
    # ────────────────────────────────────────────────────

    def peek_otp(
        self,
        email_addr: str,
        issued_after: Optional[float] = None,
        wait: float = 0.0,
    ) -> Optional[str]:
        """瞄一眼收件箱里【是不是已经有】本轮的码，没有就返回 None。

        为什么要有这个（2026-08-08 实测 <测试号>@<自建域>）：
            get_auth_url 会带 login_hint=<邮箱>（registration/flow.py），OpenAI
            一看到就【抢跑发码】，比我们正式提交邮箱早整整 20 秒。之后每个
            环节再各补一封，一轮 challenge 能收到 3 封【码完全一样】的信。
            调用方先 peek 一下，命中就不用再喊服务端发第三封了。

        和 wait_for_otp 的三点区别，缺一不可：
            1. 不阻塞死等 —— wait_for_otp 有 `timeout=max(timeout,60)` 的下限，
               拿它探路会白卡一分钟；这里 wait 默认 0（打一次就走）。
            2. 拿不到不抛异常，返回 None 让调用方走原来的发码路径。
            3. **非破坏性** —— 不得把看过的邮件记进 seen 集合。否则探一次
               没探到，紧接着的 wait_for_otp 就再也看不见那几封信了。

        默认实现返回 None（= 保持原有「先发再等」行为），
        provider 想省这封信就覆盖它。
        """
        return None

    # ────────────────────────────────────────────────────
    #  号池语义（默认非池化，pooled 子类按需覆盖）
    # ────────────────────────────────────────────────────

    @property
    def exhausted(self) -> bool:
        """本号是否已判定为不可用（收不到码 / 凭证失效）。

        auth_flow 据此决定超时后要不要 retry —— 已 dead 的号
        再等一轮也是浪费。
        """
        return getattr(self, "_dead", False)

    def mark_dead(self, reason: str = "") -> None:
        """标记本号废掉。非池化 provider 默认无操作。"""
        if self.pooled:
            self._dead = True

    # ────────────────────────────────────────────────────
    #  导入格式（pooled provider 覆盖）
    # ────────────────────────────────────────────────────

    @classmethod
    def parse_line(cls, line: str) -> dict:
        """把一行导入文本解析成 account dict。

        非法行必须 **抛 ValueError 并说明原因**，不要返回 None ——
        调用方会把原因连同行号一起报给用户。

        默认实现：按 line_segments 切分并做基础校验。
        字段名固定为 seg1/seg2/...，子类通常要覆盖成有意义的名字。

        返回的 dict 会被存进 db，再由 from_config() 还原成实例。
        """
        if cls.line_segments <= 0:
            raise ValueError(f"{cls.display_name} 不支持导入号池")
        parts = [p.strip() for p in line.split("----")]
        if len(parts) != cls.line_segments:
            raise ValueError(
                f"需要 {cls.line_segments} 段（用 ---- 分隔），实际 {len(parts)} 段"
            )
        validate_email(parts[0])
        out: dict[str, Any] = {"email": parts[0].lower(), "kind": cls.kind}
        for i, p in enumerate(parts[1:], start=1):
            out[f"seg{i}"] = p
        return out

    # ────────────────────────────────────────────────────
    #  构造入口
    # ────────────────────────────────────────────────────

    @classmethod
    def from_config(
        cls,
        settings: dict,
        account: Optional[dict] = None,
    ) -> "MailProvider":
        """从「设置 + 号池记录」构造实例 —— registrar 的唯一入口。

            settings  db 里的全局配置（api_url / token / domain ...）
            account   pooled provider 从号池 claim 到的那一行；
                      非池化 provider 传 None

        子类必须实现。默认抛错以免静默构造出错误实例。
        """
        raise NotImplementedError(
            f"{cls.__name__} 未实现 from_config()"
        )

    # ────────────────────────────────────────────────────
    #  连通性自检（WebUI「测试」按钮）
    # ────────────────────────────────────────────────────

    def self_test(self) -> dict:
        """返回 {"ok": bool, "message": str}。默认表示不支持测试。"""
        return {"ok": True, "message": f"{self.display_name} 无需测试"}

    # 各 provider 在 __init__ 里都设了实例属性，这里放个类级默认值，
    # 防止将来新写的 provider 漏设时被 getattr 打成 AttributeError。
    # （auth_flow 目前不读它，纯占位。）
    last_persona = None

    def close(self) -> None:
        """Release provider-owned resources; stateless providers need no action."""

    def __repr__(self) -> str:
        return (
            f"<{self.__class__.__name__} kind={self.kind} "
            f"pooled={self.pooled} ephemeral={self.ephemeral}>"
        )


def close_provider(provider):
    """Best-effort cleanup must never replace a task's recorded outcome."""
    try:
        close = getattr(provider, "close", None)
        if callable(close):
            close()
    except Exception:
        pass
