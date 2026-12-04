"""可信会话引导和动态披露同意；状态与 Session 仍由 MuseClient 持有。

协议实现来源同 musepy.client：duwqijlk/muse-protocol。
"""
import json
import time
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit

from .errors import MuseError
from .headers import BASE, BOOTSTRAP_URL, HEADERS_HTML, HEADERS_JSON, TRUSTED_HOSTS
from .navigation import _compute_sec_fetch_site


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


def activate_session(self, frl_access_token, *, parse_onboarding):
    if not isinstance(frl_access_token, str) or not frl_access_token.strip():
        raise MuseError("activate_session 缺少 frl_access_token")
    url, method, hops = BOOTSTRAP_URL, "POST", 0
    prev_host = "muse.ai"
    while True:
        cur_host = urlsplit(url).hostname
        headers = self._h(HEADERS_HTML, {"sec-fetch-site": _compute_sec_fetch_site(prev_host, cur_host)})
        if method == "POST":
            headers.update({
                "content-type": "application/x-www-form-urlencoded", "origin": BASE,
                "referer": BASE + "/", "cache-control": "max-age=0",
            })
            response = self.s.post(url, impersonate=self.fp, headers=headers,
                                   data=urlencode({"frl_access_token": frl_access_token}), allow_redirects=False)
        else:
            response = self.s.get(url, impersonate=self.fp, headers=headers, allow_redirects=False)
        if response.status_code in (301, 302, 303, 307, 308):
            hops += 1
            if hops > 8:
                raise MuseError("activate_session 重定向次数过多")
            prev_host = cur_host
            next_method = method if response.status_code in (307, 308) else "GET"
            url, method = self._trusted_location(response.headers.get("location"), url), next_method
            continue
        break
    if response.status_code != 200:
        raise MuseError(f"activate_session 引导失败 {response.status_code}: {response.text[:120]}")
    final = urlsplit(url)
    if final.hostname != "muse.ai":
        raise MuseError(f"activate_session 最终落在非 muse.ai 域（{final.hostname}）")
    onboarding = parse_onboarding(response.text)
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
        "saw_meta_ai_tos": False, "client_request_timestamp": str(int(time.time())),
        "entry_point": "web_onboarding_flow", "nux_type": "ROW",
        "disclosure_version": version, "disclosure_text": text,
    }
    headers = self._h(HEADERS_JSON)
    referer = (onboarding or {}).get("source_url")
    if referer:
        headers["referer"] = referer
    response = self.s.post(BASE + "/api/hatch/accept-tos", impersonate=self.fp, headers=headers,
                           data=json.dumps(body, ensure_ascii=False, separators=(",", ":")))
    if response.status_code == 403:
        raise MuseError(f"accept-tos 403: {response.text[:200]}")
    if response.status_code != 200:
        raise MuseError(f"accept-tos {response.status_code}: {response.text[:200]}")
    return response
