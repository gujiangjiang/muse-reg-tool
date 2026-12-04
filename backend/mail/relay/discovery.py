"""Relay credentials and same-origin endpoint discovery."""
import re
import urllib.parse
from backend.mail.logging import mail_logger
logger = mail_logger("backend.mail.providers.icloud_relay")


def _extract_credentials(url: str) -> dict:
    """从中转链接里**就近**捞出 email 和 access key，不判断这是"哪一家"。

    凭据可能藏在三个地方（实测四家各不相同）：
        fragment  https://flysms.xyz/icloud/pickup#email=xx&key=tok_xx
        query     https://ic.youyangai.top/pickup?email=xx&key=tok_xx
        路径段    https://xx.kdns.fr/pickup/<key>/<email>
                  https://icloud-api.top/s/<token>/<email>

    ⚠️ 这里只做「读参数」，**不推断任何取件方式**。谁有 API、走 GET 还是
       POST、参数叫什么名字，一律由 `_discover_endpoints` 从页面自己吐出来的
       内容里现挖 —— 老代码栽在「有 email+key ⇒ 一定有 /api/pickup/messages」
       这个假设上（ic.youyangai 没这个路由，直接 404 判死）。

    找不到就返回空 dict，取件照样能走（HTML 页面式压根不需要凭据）。
    """
    parts = urllib.parse.urlsplit(url or "")
    out: dict = {}

    # ① fragment / query 里的键值对
    for blob in (parts.fragment, parts.query):
        q = dict(urllib.parse.parse_qsl(blob or ""))
        for k, v in q.items():
            v = (v or "").strip()
            if not v:
                continue
            lk = k.lower()
            if "@" in v and not out.get("email"):
                out["email"] = v.lower()
            elif lk in ("key", "token", "access_key", "accesskey", "k") \
                    and not out.get("key"):
                out["key"] = v

    # ② 路径段：带 @ 的是邮箱，它前面那段通常就是 key
    segs = [urllib.parse.unquote(s) for s in parts.path.split("/") if s]
    for i, s in enumerate(segs):
        if "@" in s:
            out.setdefault("email", s.lower())
            if i > 0:
                out.setdefault("key", segs[i - 1])
            break

    return out


_RE_API_PATH = re.compile(
    r"""(/[A-Za-z0-9_\-./]{0,60}?"""
    r"""(?:messages|mails?|inbox|letters|pickup|codes?)"""
    r"""[A-Za-z0-9_\-./]{0,30})["'`]""",
    re.I,
)


_API_SKIP = ("email-decode", "cloudflare", "cdn-cgi", "sentry", "analytics",
             "/static/", "/assets/", ".js", ".css", ".map", ".png", ".svg")


_RE_SCRIPT_SRC = re.compile(r"""<script[^>]+src\s*=\s*["']([^"']+)["']""", re.I)


def _discover_endpoints(html: str, base_url: str, fetch=None) -> list[str]:
    """挖出页面自己调用的接口地址，按出现顺序去重。

    只挖不猜：真没写就一个都不返回（纯 HTML 站本来也不需要接口）。

    ⚠️ 两种前端要分开对付：
       · 服务端渲染的（ccmkil）——接口地址就在 HTML 里，一挖就到。
       · 单页应用（flysms）——骨架页只有 339 字节，接口地址在外链 bundle 里。
         所以 HTML 里挖不到时，**跟进它引用的脚本再挖一次**。
         fetch 传 None 就跳过这步（给单元测试用，不发网络请求）。
    """
    parts = urllib.parse.urlsplit(base_url or "")
    root = urllib.parse.urlunsplit((parts.scheme, parts.netloc, "", "", ""))
    # 页面自身所在目录，用来补全"半截"路径（见下面 harvest 的说明）
    prefix = "/".join(parts.path.rstrip("/").split("/")[:-1])
    seen: set[str] = set()
    out: list[str] = []

    def add(path: str) -> None:
        path = "/" + path.strip("/")
        if any(x in path.lower() for x in _API_SKIP):
            return
        url = root + path
        if url not in seen:
            seen.add(url)
            out.append(url)

    def harvest(text: str) -> None:
        for m in _RE_API_PATH.finditer(text or ""):
            path = m.group(1).rstrip("/")
            add(path)
            # 打包器爱把路径拼起来写：
            #     `${`/icloud/`.replace(/\/$/,``)}/api/pickup/messages`
            # 正则只能抓到后半截 `/api/pickup/messages`，直接请求会 404
            # （真地址是 /icloud/api/pickup/messages）。所以把页面自己所在的
            # 目录当前缀再补一个候选 —— 不写死任何域名或站点结构。
            if prefix and not path.startswith(prefix + "/"):
                add(prefix + path)

    harvest(html)
    if out or fetch is None:
        return out

    # 骨架页：跟进同源脚本（只看前 3 个，够用且不至于把首轮探测拖慢）
    for src in _RE_SCRIPT_SRC.findall(html or "")[:8]:
        js_url = urllib.parse.urljoin(base_url, src)
        if urllib.parse.urlsplit(js_url).netloc != parts.netloc:
            continue        # 第三方 CDN 脚本不看
        try:
            harvest(fetch(js_url))
        except Exception as e:
            logger.debug("[icloud_relay] 读脚本 %s 失败: %s", js_url, e)
        if out:
            break

    # 候选排序：像接口的排前面，省掉在页面路径上白跑几次请求。
    # 首轮探测最贵（flysms 实测 6 个候选挨个试要 16 秒，而 OTP 窗口只有 60 秒），
    # 排序不改变正确性 —— 谁出货还是由 parse_relay_html 说了算。
    def score(u: str) -> tuple:
        low = u.lower()
        return (
            0 if "/api/" in low else 1,          # 带 /api/ 的最像
            0 if low.rstrip("/").split("/")[-1] in (
                "messages", "mails", "mail", "inbox", "codes") else 1,
            len(u),                               # 同分时短的优先
        )

    out.sort(key=score)
    return out
