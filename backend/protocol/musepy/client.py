"""
muse.ai 注册与邀请码兑换协议客户端（纯 HTTP，无浏览器）

基于 duwqijlk/muse-protocol 实现，使用 default_headers=False 精确区分
Document 导航请求头与 CORS fetch 请求头（防止 curl_cffi 将 sec-fetch-user:?1 与
upgrade-insecure-requests:1 混入 fetch POST 触发 Meta 自动化检测）。
"""

import json
import logging
import random
import re
import time
import uuid
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit

from curl_cffi import requests as cr
from backend.network.tls_retry import TlsRetrySession, TLS_ERROR_MARKERS

logger = logging.getLogger("muse.client")

from backend.protocol.musepy.headers import (
    BASE,
    BOOTSTRAP_URL,
    TRUSTED_HOSTS,
    AYMH_HOSTS,
    TOS_VERSION,
    CHROME142_UA,
    CHROME142_COMMON,
    HEADERS_JSON,
    HEADERS_GET,
    HEADERS_HTML,
    DISCLOSURE_TEXT_JA,
)


_TLS_ERROR_MARKERS = TLS_ERROR_MARKERS


from backend.protocol.musepy.navigation import (
    _registrable_domain,
    _compute_sec_fetch_site,
)


from backend.network.proxy import (
    normalize_proxy,
)


class _TlsRetrySession(TlsRetrySession):
    """Compatibility wrapper preserving protocol retry policy."""
    def __init__(self, inner, retries=2, backoff=1.2):
        super().__init__(inner, retries=retries, backoff=backoff, logger=logger,
                         message="TLS 握手瞬断，%.1fs 后原会话重试 (%d/%d): %s")


from backend.protocol.musepy.errors import (
    MuseError,
    MuseAuthError,
)


from backend.protocol.musepy.authentication import parse_two_factor_methods


class MuseClient:
    """一个账号 = 一个 Session（一个出口 IP）"""

    def __init__(self, proxy=None, impersonate="chrome142", lang="ja", timeout=60):
        self.fp = impersonate
        self.lang = "ja,en-US;q=0.9,en;q=0.8" if lang == "ja" else lang
        self.raw_lang = lang
        self.proxy = normalize_proxy(proxy)
        self.timeout = timeout
        raw_session = cr.Session(
            impersonate=impersonate,
            default_headers=False,
            proxies={"http": self.proxy, "https": self.proxy} if self.proxy else {"http": "", "https": ""},
            timeout=timeout,
        )
        raw_session.trust_env = False
        self.s = _TlsRetrySession(raw_session)
        self.csrf = None
        self.waterfall_id = _uuid()
        self.account_id = None
        self.tos_content_version = None
        self.requires_name = True
        self.onboarding = None
        self.home_url = BASE + "/"

    # ---------- 基础设施 ----------

    def _h(self, base, extra=None, priority="u=1, i"):
        h = dict(base)
        if extra:
            h.update(extra)
        h["accept-language"] = self.lang
        if priority and "priority" not in h:
            h["priority"] = priority
        return h

    def _json(self, resp):
        try:
            return resp.json() or {}
        except Exception:
            return {}

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass

    # ---------- 注册流程 ----------

    def open_home(self):
        """手动按真实 Chrome 跨站重定向规则跟随 aymh 循环，确保 facebook/meta 种下的 datr 不带异常头。"""
        url = BASE + "/"
        prev_host = None
        for _ in range(12):
            cur_host = urlsplit(url).hostname
            hdr = self._h(HEADERS_HTML, {
                "sec-fetch-site": _compute_sec_fetch_site(prev_host, cur_host),
            }, priority="u=0, i")
            r = self.s.get(url, impersonate=self.fp, headers=hdr, allow_redirects=False)
            if r.status_code in (301, 302, 303, 307, 308):
                loc = r.headers.get("location")
                if not loc:
                    break
                next_url = urljoin(url, loc)
                next_host = urlsplit(next_url).hostname
                if next_host not in AYMH_HOSTS:
                    raise MuseError(f"open-home 非预期重定向域: {next_host}")
                prev_host = cur_host
                url = next_url
                continue
            if r.status_code >= 400:
                raise MuseError(f"open-home {r.status_code}: {r.text[:120]}")
            self.home_url = url
            # 模拟真实浏览器 CookieMonster + Facebook Pixel 客户端 Cookie（wd / dpr / _fbp）
            self.s.cookies.set("wd", "1440x820", domain=".muse.ai", path="/")
            self.s.cookies.set("dpr", "2", domain=".muse.ai", path="/")
            fbp = f"fb.1.{int(time.time() * 1000)}.{random.randint(10**17, 10**18 - 1)}"
            self.s.cookies.set("_fbp", fbp, domain=".muse.ai", path="/")
            try:
                self.s.get(
                    BASE + "/api/consent/status",
                    impersonate=self.fp,
                    headers=self._h(HEADERS_GET, {"referer": url}),
                )
            except Exception:
                pass
            return r
        raise MuseError("open-home 重定向次数过多")

    def restart(self, resume=False):
        """开启注册流程，生成全程共享的 waterfall_id 并返回 csrf_token。"""
        self.waterfall_id = _uuid()
        init_headers = self._h(HEADERS_JSON, {
            "referer": getattr(self, "home_url", BASE + "/"),
            "X-Hatch-Waterfall-Id": self.waterfall_id,
        })
        r = self.s.post(
            BASE + "/api/auth/native/restart",
            impersonate=self.fp,
            headers=init_headers,
            data=json.dumps({"resume": bool(resume)}, separators=(",", ":")),
        )
        if r.status_code not in (200, 201):
            raise MuseError(f"restart {r.status_code}: {r.text[:120]}")
        data = self._json(r)
        self.csrf = data.get("csrf_token")
        if not self.csrf:
            raise MuseError("restart 未返回 csrf_token")
        return self.csrf

    from backend.protocol.musepy.authentication import (
        _auth_headers as _auth_headers,
        send_otp as send_otp,
        confirm_otp as confirm_otp,
        _read_auth_response as _read_auth_response,
        _update_auth_state as _update_auth_state,
        send_two_factor_code as send_two_factor_code,
        confirm_two_factor as confirm_two_factor,
        register_completion as register_completion,
    )

    def session_cookie(self, name="hatch_sess"):
        for c in self.s.cookies.jar:
            if c.name == name:
                return c.value
        return None

    def set_session_cookie(self, value: str, name: str = "hatch_sess", domain: str = "muse.ai"):
        if value:
            self.s.cookies.set(name, value, domain=domain, path="/")

    # ---------- 激活 ----------

    def _trusted_location(self, location, base_url):
        if (not isinstance(location, str) or not location
                or "\\" in location or any(ch.isspace() for ch in location)):
            raise MuseError("activate_session 重定向 Location 非法")
        parts = urlsplit(urljoin(base_url, location))
        if (parts.scheme != "https" or parts.hostname not in TRUSTED_HOSTS
                or parts.username is not None or parts.password is not None
                or parts.port not in (None, 443)):
            raise MuseError("activate_session 重定向目标不受信任")
        return urlunsplit(("https", parts.hostname, parts.path or "/", parts.query, ""))

    def activate_session(self, frl_access_token):
        if not isinstance(frl_access_token, str) or not frl_access_token.strip():
            raise MuseError("activate_session 缺少 frl_access_token")
        url, method, hops = BOOTSTRAP_URL, "POST", 0
        prev_host = "muse.ai"
        while True:
            cur_host = urlsplit(url).hostname
            headers = self._h(HEADERS_HTML, {
                "sec-fetch-site": _compute_sec_fetch_site(prev_host, cur_host),
            })
            if method == "POST":
                headers.update({
                    "content-type": "application/x-www-form-urlencoded",
                    "origin": BASE,
                    "referer": BASE + "/",
                    "cache-control": "max-age=0",
                })
                r = self.s.post(
                    url,
                    impersonate=self.fp,
                    headers=headers,
                    data=urlencode({"frl_access_token": frl_access_token}),
                    allow_redirects=False,
                )
            else:
                r = self.s.get(url, impersonate=self.fp, headers=headers, allow_redirects=False)
            if r.status_code in (301, 302, 303, 307, 308):
                hops += 1
                if hops > 8:
                    raise MuseError("activate_session 重定向次数过多")
                prev_host = cur_host
                next_method = method if r.status_code in (307, 308) else "GET"
                url, method = self._trusted_location(r.headers.get("location"), url), next_method
                continue
            break
        if r.status_code != 200:
            raise MuseError(f"activate_session 引导失败 {r.status_code}: {r.text[:120]}")
        final = urlsplit(url)
        if final.hostname != "muse.ai":
            raise MuseError(f"activate_session 最终落在非 muse.ai 域（{final.hostname}）")
        onboarding = parse_onboarding(r.text)
        if onboarding["state"] == "waitlist":
            raise MuseError("region_waitlist")
        if onboarding["state"] != "disclosure":
            raise MuseError(f"disclosure_context_unresolved ({onboarding.get('reason')})")
        onboarding["source_url"] = urlunsplit(("https", final.hostname, final.path or "/", "", ""))
        self.onboarding = onboarding
        return onboarding

    def accept_tos(self, onboarding=None):
        text = (onboarding or {}).get("disclosure_text")
        version = (onboarding or {}).get("disclosure_version")
        if not text or not version:
            raise MuseError("accept_tos 缺少动态披露结果，请先调用 activate_session()")
        body = {
            "saw_meta_ai_tos": False,
            "client_request_timestamp": str(int(time.time())),
            "entry_point": "web_onboarding_flow",
            "nux_type": "ROW",
            "disclosure_version": version,
            "disclosure_text": text,
        }
        headers = self._h(HEADERS_JSON)
        referer = (onboarding or {}).get("source_url")
        if referer:
            headers["referer"] = referer
        r = self.s.post(
            BASE + "/api/hatch/accept-tos",
            impersonate=self.fp,
            headers=headers,
            data=json.dumps(body, ensure_ascii=False, separators=(",", ":")),
        )
        if r.status_code == 403:
            raise MuseError(f"accept-tos 403: {r.text[:200]}")
        if r.status_code != 200:
            raise MuseError(f"accept-tos {r.status_code}: {r.text[:200]}")
        return r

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

    def wake_vm(self):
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
                "connect_attempt_id": _uuid(),
                "wake_trigger": "mount",
                "open_id": _uuid(),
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

    # ---------- 兑换 ----------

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


def _uuid():
    return str(uuid.uuid4())


from backend.protocol.musepy.onboarding import (
    _flight_chunks,
    parse_onboarding,
)


def random_dob(min_year=1970, max_year=1999):
    return (
        f"{random.randint(min_year, max_year)}-"
        f"{random.randint(1, 12):02d}-"
        f"{random.randint(1, 28):02d}"
    )
