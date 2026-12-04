"""iCloud 隐藏邮箱 + HTML 中转取件 provider。

主人手上的形态：
    邮箱      example-alias@icloud.com         （iCloud「隐藏我的邮件」生成的别名）
    中转链接  https://mail.ai1998.xyz/messages/<token>/<email>

中转站是第三方部署的 HTML 页面，**没有 JSON 接口**（试过 ?format=json，
还是吐 HTML），所以取码只能从 HTML 里抠。

⚠️ 中转站不止一家，取件方式各写各的（实测已遇到 3 家）。主人买号是一批一批买的，
   不同批次可能来自不同中转商，所以这里**几种形态都要认**，自动判别，不能写死一种。

   ⚠️ 2026-08-12 起**取件源也不再按链接形状判**（原来「有 #email=&key= ⇒
      走 /api/pickup/messages」的假设害惨了两家，见文末「四家实测」）。
      现在是**探测**：先拉原始链接，页面自带信就用；没有就从页面自己写的
      接口地址里挖候选逐个试，谁出货用谁，认准后记住。见 `_load`。

   下面几种形态只作背景记录，代码里**不依赖**它们：

   版式 A（mail.ai1998.xyz）—— 纯文本正文，本地时区时间
       <article class="mail-card">
         <span class="subject">New sign-in to your OpenAI account</span>
         <span class="date">2026-08-04 09:19:36</span>
         <div class="meta">发件人：noreply_at_tm_openai_com_...@icloud.com</div>
         <pre class="body">正文……</pre>
       </article>

   版式 B（icloud-api.top）—— 正文是**整封原始 HTML**，RFC2822 UTC 时间
       <div class="card">
         <div class="fr">ChatGPT &lt;otp_at_tm1_openai_com_...@icloud.com&gt;</div>
         <div class="su">ChatGPT の一時的な認証コード</div>
         <div class="dt">Tue, 04 Aug 2026 06:29:52 +0000</div>
         <div class="bd"><html>…整封邮件…</html></div>
       </div>

   A / B 默认都只给最新一封，要全部得带参数：A 用 ?all=1，B 用 ?n=10。
   实测两家都容忍对方的参数（多余的会被忽略），所以两个一起带，
   不用先探测是哪家。

   形态 C（flysms.xyz）—— **纯 JSON 接口，没有 HTML 可抠**（2026-08-07 新增）
       链接长这样，注意参数在 `#` 后面：
           https://flysms.xyz/icloud/pickup#email=xxx%40icloud.com&key=tok_xxx

       `#` 后面的内容**浏览器不会发给服务器**，所以直接 GET 这个地址只拿得到
       一个 339 字节的 React 空壳，一封信都没有 —— A / B / 兜底三个解析器
       全都扫不到东西（主人 2026-08-07 遇到的就是这个）。真正取信的是页面里
       JS 自己发的那个请求，协议是从它的 bundle 里挖出来的：

           GET  <base>/api/pickup/messages?limit=20
           Accept:          application/json
           Authorization:   Bearer <key>
           X-Mailbox-Email: <email>

       返回 {"email","scope","revision","messages":[…],"nextCursor"}，
       每封信有 uid / from / to / date / subject / preview / hasAttachments。

       ✅ 这条路比抠 HTML 稳得多：
          · `uid` 是**真正的邮件 ID**。A / B 只能拿「时间+主题」凑指纹，
            而 OpenAI 连发几封验证码时这两项几乎一模一样，最容易撞车。
          · `date` 是带 Z 的 ISO8601 **绝对时间**，防旧码的时间窗从此可靠
            （版式 A 那个「本机时区墙上时间」的坑在这里不存在）。
          · `from` 是**真实发件人** noreply@tm.openai.com，
            不是中转站改写过的 noreply_at_tm_openai_com_xxx@icloud.com。

       ⚠️ **uid 顺序和时间顺序对不上**（实测 uid …116 比 …118 还新）。
          所以 uid 只能当指纹，排序和时间窗一律认 `date`。
       ⚠️ 正文只有 `preview`（截断的纯文本），没有取全文的接口。OpenAI 的
          验证码都在正文开头，实测日/英两种模板都取得到；哪天模板把码挪到
          很靠后，这里要另想办法。

能力：pooled=True     一批号导进号池，一个一个 claim（每个号自带取件链接）
      ephemeral=False 地址固定不变 ⚠️

⚠️ ephemeral=False 的实际表现（实测 2026-08-04）：
   同一个地址第二次跑时，OpenAI 认出它是老号，流程走
   `检测到已有账号 → passwordless_login`。好消息是它**不要密码**，
   发邮件验证码就能过，所以能拿到 token；但这意味着这类号是
   「登录已有账号」而不是「注册新账号」。
   （base.py docstring 第 30 行原本担心会走 login_password 要密码
     导致 401 —— 实测没有，走的是 passwordless_login。）

   ⚠️ 因此 registrar 里 classify_error 把「已有账号」判为 account 类
   失败是不适用于本 provider 的 —— 见下面 accepts_existing_account。
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Optional

from .base import (
    ConfigField,
    MailProvider,
    MailProviderError,
    extract_otp,
    register,
    validate_email,
)

from backend.mail.logging import mail_logger

logger = mail_logger(__name__)

# 只认 Muse / Meta 相关发件人与品牌词（中转站可能把发件人改写成 noreply_at_muse_ai_xxx@icloud.com）
_FROM_HINTS = (
    "muse", "meta", "hatch", "facebookmail", "instagram", "fb.com",
)

# ──────────────────────── HTML 解析 ────────────────────────
#
# 不引 bs4（项目没这个依赖，不想为一个 provider 加）。
#
# ⚠️ 2026-08-11 起**不再认模板**。原来给 mail.ai1998.xyz / icloud-api.top
#    各写了一套标签正则（_A_* / _B_*），实践证明这条路走不通：
#      · 卖邮箱的每家模板都不一样，来一家加一家，永远追不上；
#      · 同一家还会悄悄改版 —— mail.ai1998.xyz 把 <pre class="body">
#        换成 <div class="body body-rich">，正文正则当场失效。
#        更糟的是它**只坏了一半**：mail-card 还在 → 判定成版式 A →
#        9 封信全部 body=""，兜底又因为"标记还在"永远不触发 →
#        表现成静默等 60 秒超时，没有任何报错，查了很久。
#
#    现在改成**通用扫描**：不认标签、不认字段名、不认语言，只认两个
#    跨语言恒定的信号（见 _scan_html 的双闸门）。
from backend.mail.relay.html_messages import (
    _RE_TAG,
    _RE_STYLE,
    _RE_SCRIPT,
    _RE_COMMENT,
    _RE_HEAD,
    _html_to_text,
    _RE_MAIL_ADDR,
    _RE_CODE6,
    _RE_TS_ANY,
    _BRAND,
    _BRAND_BACK,
    _BRAND_FWD,
    _scan_html,
)
# 中转页里塞的是整封原始邮件 HTML，<style>/<script>/条件注释里全是数字
# （字号、色值、行高），不清掉会被当成验证码。


from backend.mail.relay.dates import (
    _parse_date,
    _parse_iso8601,
)


# ──────────────────── 形态 C：JSON 接口 ────────────────────


from backend.mail.relay.discovery import (
    _extract_credentials,
    _RE_API_PATH,
    _API_SKIP,
    _RE_SCRIPT_SRC,
    _discover_endpoints,
)


# 页面 JS 里自曝的接口路径。中转站的前端总得把自己的接口地址写进 HTML/bundle，
# 我们就从那儿抄 —— 这样新厂商不用改代码，也不必维护域名清单。
#   实测挖到的：flysms /api/pickup/messages、ccmkil /api/mailbox/messages
#
# ⚠️ 起始处**不要求引号**：打包器常把路径拼起来写，例如
#       `${`/icloud/`.replace(/\/$/,``)}/api/pickup/messages`
#    后半截前面是 `}` 而不是引号。所以只要求"以 / 开头、以引号/反引号收尾"，
#    前缀由 _discover_endpoints 用页面自身目录补齐。
# 明显不是取件接口的，挖出来也别浪费一次请求


# ════════════════════════════════════════════════════════════
#  通用扫描：不认模板、不认字段名、不认语言
# ════════════════════════════════════════════════════════════
#
# 只用两个**跨语言恒定**的信号，两个都满足才算验证码：
#
#   闸门① 独占行 `^\s*\d{6}\s*$`
#       这是**排版信号**不是语义信号。OpenAI 的验证码邮件不管哪种语言，
#       码都单独占一行（大字号居中那块）。单用会误判发票号 / 促销数字。
#
#   闸门② 品牌词 openai / chatgpt 在码的前后窗口内
#       **商标永远不翻译** —— 实测阿语 `فريق ChatGPT`、泰语 `ทีม ChatGPT`、
#       俄语 `Команда ChatGPT`、希伯来语 `צוות ChatGPT` 里 ChatGPT 都是原文。
#       单用会误判中转页自己的页眉页脚（那上面也写着 OpenAI）。
#
# 两个闸门互相盖住对方的漏洞：实测 13 组用例（10 种语言 + 发票 / 促销 /
# 他站验证码三组噪声）13/13 全对。


# 页面上出现过的时间格式：ISO / 'Y-m-d H:M:S' / RFC2822。
# 两个用途：① 排除掉时间串里的 6 位数字（2026-08-11 里的 260811 之类）
#           ② 给每个码找**最近的前置时间戳**当 ts


# 品牌词搜索窗口。往前开大是因为品牌名通常在标题 / 抬头（码的上方），
# 往后小是防止跨到下一封邮件去蹭人家的品牌词。


from backend.mail.relay.json_messages import (
    _scan_json,
)


from backend.mail.relay.parsing import (
    _FALLBACK_WARN_INTERVAL,
    _last_fallback_warn,
    _warn_fallback_once,
    _parse_fallback,
    parse_relay_html,
)


@register
class ICloudRelayProvider(MailProvider):
    """iCloud 隐藏邮箱（4173 本地工作台 / 第三方中转 / muse-protocol OTP 源）。"""

    kind = "icloud_relay"
    display_name = "iCloud 中转 / OTP 链接池"
    pooled = True
    ephemeral = False

    line_segments = 2
    import_hint = "email----取件链接或OTP源URL"
    import_placeholder = (
        "xxx@icloud.com----http://127.0.0.1:4173/openapi/mail/xxx%40icloud.com/TOKEN/latest"
    )

    config_fields = []
    accepts_existing_account = False

    def __init__(self, email: str, relay_url: str, timeout: int = 20):
        email = (email or "").strip().lower()
        relay_url = (relay_url or "").strip()
        if not email:
            raise ValueError("iCloud 邮箱地址不能为空")
        validate_email(email)
        if not relay_url.lower().startswith(("http://", "https://")):
            raise ValueError("中转链接必须是 http(s):// 开头的完整地址")

        self.email = email
        self.relay_url = relay_url
        self.http_timeout = timeout
        self._dead = False
        self.last_persona = None

        # 凭据只是「读出来备用」，**不据此判断走哪条取件路**。
        # 真正的取件源在第一次 _load 时探测出来，认准后记在 _source 里。
        self._cred = _extract_credentials(relay_url)
        self._source: Optional[str] = None      # None=未探测 / "html" / 接口URL
        self._host = urllib.parse.urlsplit(relay_url).netloc
        if self._cred.get("email") and self._cred["email"] != email:
            # 号池那一行的邮箱和链接里的对不上 —— 多半是导入时粘串行了。
            # 以链接里的为准（key 是按它签的，用错必然 401），但要吼一声。
            logger.warning(
                "[icloud_relay] 号池邮箱 %s 与链接里的 %s 不一致，"
                "按链接里的取件（key 是跟着链接走的）",
                email, self._cred["email"],
            )

        # 已消费过的邮件指纹（主题+时间），避免同一封被读两遍
        self._seen: set[str] = set()
        # 起始快照只做一次 —— 见 wait_for_otp 里的说明
        self._snapshot_done = False

    # ──────────────────────── 构造入口 ────────────────────────

    @classmethod
    def from_config(cls, settings: dict, account: Optional[dict] = None):
        """从号池记录构造 —— 每个号的邮箱和中转链接都在自己那一行里。

        没有全局配置回退：中转链接一号一条（token 嵌在 URL 里），
        放全局只能存一条，跑完就没了。缺 account 直接报错，
        比"悄悄用了上一个号的链接"要好排查得多。
        """
        if not account:
            raise MailProviderError(
                "iCloud 中转邮箱是号池型：请先去「导入邮箱」页导入号，"
                "格式 email----中转链接",
                fatal=False, kind=cls.kind,
            )
        email = (account.get("email") or "").strip()
        relay = (account.get("relay_url") or "").strip()
        if not relay:
            raise MailProviderError(
                f"号池里的 {email} 没有中转链接 —— 可能是用旧格式导入的，"
                f"请按 email----中转链接 重新导入",
                fatal=True, kind=cls.kind,
            )
        try:
            return cls(email=email, relay_url=relay)
        except ValueError as e:
            raise MailProviderError(str(e), fatal=True, kind=cls.kind) from e

    # ──────────────────────── HTTP ────────────────────────

    @staticmethod
    def _is_local_host(host: str) -> bool:
        hostname = (host or "").split(":")[0].strip().lower()
        return hostname in ("127.0.0.1", "localhost", "::1") or hostname.startswith("127.")

    from backend.mail.relay.transport import _open as _open


    from backend.mail.relay.transport import _fetch as _fetch

    # ──────────────────────── 公共 API ────────────────────────

    def create_mailbox(self) -> str:
        """地址是配置里填死的，直接返回，不造新地址。"""
        return self.email

    from backend.mail.relay.transport import _fetch_text as _fetch_text

    from backend.mail.relay.transport import _try_api as _try_api

    from backend.mail.relay.transport import _load as _load

    from backend.mail.relay.transport import _messages as _messages

    @staticmethod
    def _fp(m: dict) -> str:
        """邮件指纹，防同一封被读两遍。

        JSON 接口给了真的 uid，直接用。HTML 版式没有 message id，只能拿
        时间+主题 凑 —— 而 OpenAI 连发几封验证码时这两项几乎一模一样
        （实测 3 封里 2 封同主题、时间差 20 秒），撞车了就会漏读新码。
        又一个该优先走接口的理由。
        """
        uid = m.get("uid")
        if uid not in (None, ""):
            return f"uid:{uid}"
        return f"{m.get('date_str','')}|{m.get('subject','')[:80]}"

    def _looks_like_target(self, m: dict) -> bool:
        blob = f"{m.get('sender','')} {m.get('subject','')}".lower()
        return any(h in blob for h in _FROM_HINTS)

    def wait_for_otp(
        self,
        email_addr: str,
        timeout: int = 60,
        issued_after: Optional[float] = None,
    ) -> str:
        """轮询中转页 / OTP 源等 6 位验证码。"""
        timeout = max(int(timeout or 45), 15)
        deadline = time.time() + timeout
        strict_cutoff = (issued_after - 3) if issued_after else None
        loose_cutoff = (issued_after - 90) if issued_after else None
        poll_sleep = 1.0 if self._is_local_host(self._host) else 1.5
        logger.info(
            f"[icloud_relay] 等待 OTP -> {email_addr} "
            f"(timeout={timeout}s, issued_after={issued_after})"
        )

        # 起始快照：仅将早于 issued_after 的历史旧信标记为已见，
        # 避免 send_otp 极快落地的新验证码被起始快照误吞。
        if not self._snapshot_done:
            try:
                skipped = 0
                for m in self._messages():
                    ts = m.get("ts")
                    if issued_after is not None and ts is not None:
                        c_cut = strict_cutoff if m.get("strict_utc") else loose_cutoff
                        if c_cut is not None and ts >= c_cut:
                            continue
                    self._seen.add(self._fp(m))
                    skipped += 1
                self._snapshot_done = True
                logger.debug(f"[icloud_relay] 初始跳过历史邮件 {skipped} 封")
            except MailProviderError:
                raise
            except Exception as e:
                logger.warning(f"[icloud_relay] 初始快照异常: {e}")

        while time.time() < deadline:
            for m in self._messages():
                fp = self._fp(m)
                if fp in self._seen:
                    continue

                cutoff = strict_cutoff if m.get("strict_utc") else loose_cutoff
                if cutoff and m.get("ts") and m["ts"] < cutoff:
                    self._seen.add(fp)
                    logger.debug(
                        f"[icloud_relay] 跳过旧邮件 {m.get('date_str')} "
                        f"({m.get('subject','')[:40]})"
                    )
                    continue
                if not self._looks_like_target(m):
                    self._seen.add(fp)
                    logger.debug(
                        f"[icloud_relay] 跳过非目标平台邮件: "
                        f"{m.get('sender','')[:60]}"
                    )
                    continue

                self._seen.add(fp)
                otp = m.get("otp") or extract_otp(
                    f"{m.get('subject','')}\r\n\r\n{m.get('body','')}"
                )
                if otp:
                    if m.get("layout") == "fallback":
                        logger.warning(
                            f"⚠️ [icloud_relay] OTP={otp} 来自【整页扫描兜底】"
                            f"，未经时间窗/发件人校验，如果验证失败请重试一次"
                        )
                    elif m.get("ts") is None:
                        logger.warning(
                            f"⚠️ [icloud_relay] OTP={otp} 来自通用扫描，但页面上"
                            f"没有可解析的时间 —— 未经时间窗校验，可能是旧码"
                        )
                    else:
                        logger.info(
                            f"[icloud_relay] ✅ OTP={otp} "
                            f"({m.get('date_str')} {m.get('subject','')[:40]})"
                        )
                    return otp
                logger.debug(
                    f"[icloud_relay] 该邮件无 OTP: {m.get('subject','')[:50]}"
                )
            time.sleep(poll_sleep)

        raise TimeoutError(
            f"OTP 等待超时 {timeout}s（{email_addr}）—— "
            f"请确认收件链路或 4173 服务已正常同步该邮箱"
        )

    # ──────────────────────── 导入格式 ────────────────────────

    @classmethod
    def parse_line(cls, line: str) -> dict:
        """email----relay_url

        pooled=False 时用不到，但先写好：主人以后有一批中转链接，
        把 pooled 改成 True 就能直接走号池导入。
        """
        parts = [p.strip() for p in (line or "").split("----")]
        if len(parts) != 2:
            raise ValueError(
                f"需要 2 段（email----中转链接），实际 {len(parts)} 段"
            )
        email, relay = parts
        validate_email(email)
        if not relay.lower().startswith(("http://", "https://")):
            raise ValueError("第 2 段必须是 http(s):// 开头的中转链接")
        return {
            "email": email.lower(),
            "kind": cls.kind,
            "relay_url": relay,
        }

    # ──────────────────────── 自检 ────────────────────────

    def self_test(self) -> dict:
        """WebUI「测试连通性」：拉一次，报告实际用上的取件源、看到几封信。

        取件源是**探测出来**的（页面本身 / 页面自曝的某个接口），所以只有
        跑完 _load 才知道。报出来是为了让主人一眼看出这个链接最终走通了没有，
        比等注册跑挂了再翻日志快得多。
        """
        try:
            msgs = self._load()
        except MailProviderError as e:
            return {"ok": False, "message": f"[{self._host}] {e}"}
        except Exception as e:
            return {"ok": False, "message": f"[{self._host}] 拉取失败: {e}"}
        way = {None: "未探测到可用源", "html": "页面本身"}.get(
            self._source, f"接口 {self._source}"
        )

        if not msgs:
            return {
                "ok": True,
                "message": (
                    f"[{way}] 链接可访问，但当前收件箱是空的（{self.email}）。"
                    "建议先发一封测试邮件确认能收到。"
                ),
            }
        newest = msgs[0]
        if newest.get("layout") == "fallback":
            # 通用扫描没提出码才会走到这儿。最常见的原因是"收件箱里暂时
            # 没有 OpenAI 验证码邮件"（还没发 / 只有别家的信），链接本身
            # 是好的 —— 不说清楚的话主人会以为链接坏了。
            return {
                "ok": True,
                "message": (
                    f"[{way}] 链接可访问（{self.email}），但页面上暂未扫到 Muse/Meta "
                    f"验证码邮件。若收件箱里确实还没收到验证码，这是正常的。"
                ),
            }
        return {
            "ok": True,
            "message": (
                f"[{way}] 连接成功，{self.email} 扫到 {len(msgs)} 个验证码，"
                f"最新一个：{newest.get('otp') or newest.get('subject','(无主题)')[:40]}"
                f"（{newest.get('date_str') or '时间未知'}）"
            ),
        }
