"""Relay HTTP/discovery operations; state remains owned by the Provider."""
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional
from backend.mail.contracts import MailProviderError
from backend.mail.logging import mail_logger
from .discovery import _discover_endpoints
from .parsing import parse_relay_html
logger = mail_logger("backend.mail.providers.icloud_relay")


def _open(self, req: urllib.request.Request):
    """发请求时按目标区分代理：本地中转（如 127.0.0.1:4173）强制直连，防 Clash 报 502。"""
    url = req.full_url if hasattr(req, "full_url") else str(req)
    host = urllib.parse.urlsplit(url).netloc
    if self._is_local_host(host):
        direct_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return direct_opener.open(req, timeout=self.http_timeout)
    return urllib.request.urlopen(req, timeout=self.http_timeout)


def _fetch(self) -> str:
    """拉中转页 HTML。

    两家中转的"看全部"参数不一样（A 用 all=1，B 用 n=N），默认都只给
    最新一封。实测两家都会忽略自己不认识的那个参数，所以两个一起带，
    省掉一次探测请求。
    """
    parts = urllib.parse.urlsplit(self.relay_url)
    q = dict(urllib.parse.parse_qsl(parts.query))
    q["all"] = "1"
    q.setdefault("n", "20")
    url = urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, parts.path,
         urllib.parse.urlencode(q), parts.fragment)
    )
    req = urllib.request.Request(url, headers={
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/136.0.0.0 Safari/537.36"),
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        "Cache-Control": "no-cache",
    })
    try:
        with self._open(req) as r:
            return r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        # 401/403/404 → token 失效或链接写错，是配置问题，号本身没救
        if e.code in (401, 403, 404, 410):
            raise MailProviderError(
                f"中转链接无效（HTTP {e.code}）—— token 可能过期或链接填错了",
                fatal=True, kind=self.kind,
            ) from e
        raise


def _fetch_text(self, url: str) -> str:
    """GET 一个地址，拿原始文本（给 _discover_endpoints 读 JS bundle 用）。"""
    req = urllib.request.Request(url, headers={
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/136.0.0.0 Safari/537.36"),
        "Accept": "*/*",
        "Referer": self.relay_url,
    })
    with self._open(req) as r:
        return r.read().decode("utf-8", errors="replace")


def _try_api(self, api_url: str, limit: int = 50) -> str:
    """朝一个候选接口要数据，返回**原始文本**（不解析）。

    四家实测的调法互不相同（GET+Bearer 头 / POST+JSON 体 / …），所以这里
    不猜哪种对，四种组合挨个试，**谁返回的东西能被解析出邮件，谁就是对的**
    —— 判定权交给 `parse_relay_html`，不由这里的形态假设决定。

    任何失败（404 / 401 / 超时 / 不是 JSON）都只返回空串 = "这条路没走通"，
    绝不抛致命错误。老代码把 404 判死，结果 ic.youyangai 这种没有该路由、
    但 HTML 页面完全正常的站被一棒子打死。
    """
    cred = self._cred
    email = cred.get("email") or self.email
    key = cred.get("key") or ""
    ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36")
    base_hdr = {
        "Accept": "application/json, text/plain, */*",
        "User-Agent": ua,
        "Referer": self.relay_url,
        "Cache-Control": "no-cache",
    }

    attempts: list[tuple[str, dict, Optional[bytes]]] = []
    # ① GET + Bearer 头（flysms 那家）
    q = urllib.parse.urlencode({"limit": limit})
    attempts.append((
        f"{api_url}?{q}",
        {**base_hdr, "Authorization": f"Bearer {key}", "X-Mailbox-Email": email},
        None,
    ))
    # ② POST + JSON 体（ccmkil 那家：{email, access_key, limit}）
    if key:
        body = json.dumps(
            {"email": email, "access_key": key, "key": key, "limit": limit}
        ).encode()
        attempts.append((
            api_url, {**base_hdr, "Content-Type": "application/json"}, body,
        ))
    # ③ GET + query 带凭据（有些站就认 query）
    if key:
        q2 = urllib.parse.urlencode(
            {"email": email, "key": key, "access_key": key, "limit": limit}
        )
        attempts.append((f"{api_url}?{q2}", dict(base_hdr), None))

    for url, hdr, body in attempts:
        try:
            req = urllib.request.Request(url, data=body, headers=hdr)
            with self._open(req) as r:
                txt = r.read().decode("utf-8", errors="replace")
            if txt.strip():
                return txt
        except urllib.error.HTTPError as e:
            if e.code == 429:
                # 限流是暂时的，别把这条路判成死路
                logger.warning(
                    "[icloud_relay] 取件接口限流 429（Retry-After=%s）",
                    (e.headers.get("Retry-After") if e.headers else None) or "?",
                )
                return ""
            logger.debug("[icloud_relay] 候选接口 %s -> HTTP %s", url, e.code)
        except Exception as e:
            logger.debug("[icloud_relay] 候选接口 %s 异常: %s", url, e)
    return ""


def _load(self) -> list[dict]:
    """拉一次并解析。

    取件源不写死：先拉原始链接，页面自带邮件就直接用；没有就从**页面自己
    写的接口地址**里挖候选，逐个试。哪条路真出了货就记在 `self._source`，
    之后每轮（3 秒一次）直接走它，不再重复探测。

    不管字节从哪来，解析永远只有 `parse_relay_html` 这**一个**入口
    （内部就是主人说的那两种：JSON 通用扫描 + HTML 通用扫描）。
    """
    # 认准过的源，直接走
    if self._source:
        if self._source == "html":
            return parse_relay_html(self._fetch())
        raw = self._try_api(self._source)
        msgs = parse_relay_html(raw) if raw else []
        if msgs:
            return msgs
        # 认准的源突然空了（信还没到 / 接口临时抽风）→ 本轮当没信，
        # 不重新探测，避免每轮都把所有候选打一遍
        return []

    # 首轮探测：① 原始页面
    #
    # ⚠️ 判「这条路走通了」的标准是**扫描器真认出了码**，不是"解析返回了
    #    非空列表"。整页兜底（layout=fallback）总会返回一条 otp=None 的
    #    记录，拿它当"有货"会把 _source 锁死在页面上，真正有码的接口
    #    再也不会被试到（ccmkil 那家就是：骨架页只有示例数据 123456）。
    html = self._fetch()
    msgs = parse_relay_html(html)
    if any(m.get("otp") for m in msgs):
        self._source = "html"
        logger.info("[icloud_relay] 取件源=页面本身（%s）", self._host)
        return msgs

    # ② 页面（必要时连它的 JS bundle 一起）自曝的接口，逐个试
    for api in _discover_endpoints(html, self.relay_url, fetch=self._fetch_text):
        raw = self._try_api(api)
        if not raw:
            continue
        got = parse_relay_html(raw)
        if any(m.get("otp") for m in got):
            self._source = api
            logger.info("[icloud_relay] 取件源=接口 %s", api)
            return got

    # ③ 接口都没货 —— 页面兜底的结果（如果有）仍然交上去。
    #    信还没到时这里本来就该是空的，轮询会继续等。
    return msgs

    # 都没货：可能是信还没到（正常，轮询继续等），也可能是这家真取不了。
    # 不判死 —— 判死等于把号废掉，而超时至少还能 resend 重试。
    return []


def _messages(self) -> list[dict]:
    """给轮询用的包装：异常吞掉返回空列表（不该因一次网络抖动就崩）。"""
    try:
        return self._load()
    except MailProviderError:
        raise                      # 致命错误要往上抛，不能被当成"暂时没邮件"
    except Exception as e:
        logger.warning(f"[icloud_relay] 拉取邮件异常（吞掉重试）: {e}")
        return []
