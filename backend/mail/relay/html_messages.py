"""Relay HTML scanning with existing sender and code boundaries."""
import html as _html
import re
from .dates import _parse_date, _parse_iso8601


_RE_TAG = re.compile(r"<[^>]+>")


_RE_STYLE = re.compile(r"<style[^>]*>.*?</style>", re.S | re.I)


_RE_SCRIPT = re.compile(r"<script[^>]*>.*?</script>", re.S | re.I)


_RE_COMMENT = re.compile(r"<!--.*?-->", re.S)


_RE_HEAD = re.compile(r"<head[^>]*>.*?</head>", re.S | re.I)


def _html_to_text(s: str, *, split_inline: bool = False) -> str:
    """把整封 HTML 正文压成纯文本，保留换行结构。

    邮件正文是原封不动的 HTML。先砍掉 head/style/script/条件注释
    —— 里面 `font-size: 24px` `#F3F3F3` `line-height: 28px` 这类数字一大堆，
    留着的话 extract_otp 会从 CSS 里挖出一个假验证码。

    split_inline：额外把 </span> </a> </strong> 这类**行内标签**也当换行。
        _scan_html 的「独占行」闸门靠行结构判码，而 OpenAI 有的模板把码放在
        <span> 里、和邻居文字挤在同一行 → 不切开就会被闸门误杀。
        ⚠️ **默认 False**：_parse_fallback 和别的调用点一个字节都不受影响，
        只有通用扫描器传 True。行内切开对 extract_otp 是有害的（会把
        "code: <b>123456</b>" 拆散），所以不能改成默认行为。
    """
    s = _RE_HEAD.sub(" ", s or "")
    s = _RE_STYLE.sub(" ", s)
    s = _RE_SCRIPT.sub(" ", s)
    s = _RE_COMMENT.sub(" ", s)          # <!--[if mso]> 把验证码夹在中间
    tags = r"br|/p|/div|/tr|/td|/h[1-6]"
    if split_inline:
        tags += r"|/span|/a|/strong|/b|/li|/font|/em|/i"
    s = re.sub(rf"<({tags})[^>]*>", "\n", s, flags=re.I)
    s = _RE_TAG.sub(" ", s)
    s = _html.unescape(s)
    # 逐行去空白并丢掉空行：extract_otp 靠行结构防误判，一行一个字段最干净
    lines = [ln.strip() for ln in s.splitlines()]
    return "\n".join(ln for ln in lines if ln)


_RE_MAIL_ADDR = re.compile(r"[\w.+-]+@[\w.-]+")


_RE_CODE6 = re.compile(r"(?<!\d)(\d{6})(?!\d)")


_RE_TS_ANY = re.compile(
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}[ T]\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|z|[+-]\d{2}:?\d{2})?"
    r"|[A-Z][a-z]{2},\s*\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4}\s+\d{1,2}:\d{2}:\d{2}\s*[+-]\d{4}"
)


_BRAND = ("muse", "meta", "hatch", "facebookmail", "instagram")


_BRAND_BACK = 500


_BRAND_FWD = 200


def _scan_html(text: str) -> list[dict]:
    """整页通用扫描，产出经过双闸门验证的验证码列表。

    返回的字典和 _scan_json 形状一致，另加一个 `otp` 字段
    —— **认定权在闸门手里**，不能让 wait_for_otp 再拿 body 跑一遍
    extract_otp：那边第一条规则是 `<span>数字</span>` 优先，规则不同，
    会静默选出另一个码。
    """
    clean = _html_to_text(text or "", split_inline=True)
    if not clean:
        return []
    # 邮箱地址先抹掉：中转站把发件人改写成
    # noreply_at_tm_openai_com_kyedc2002s707v_54tb7719@icloud.com，
    # 里面的数字段既满足"独占行"（它自己单独一行）又满足"品牌词"
    # （地址里就有 openai）—— 双闸门都拦不住，只能提前抹。
    clean = _RE_MAIL_ADDR.sub(" ", clean)

    # 全页时间戳预扫一遍，两个用途：排除时间串里的数字、给码配最近的前置时间
    spans: list[tuple[int, int]] = []
    stamps: list[tuple[int, str, float]] = []
    for g in _RE_TS_ANY.finditer(clean):
        spans.append((g.start(), g.end()))
        ts = _parse_iso8601(g.group(0)) if "T" in g.group(0) else _parse_date(g.group(0))
        if ts:
            stamps.append((g.start(), g.group(0), ts))

    out: list[dict] = []
    seen_codes: set[str] = set()
    for m in _RE_CODE6.finditer(clean):
        code, s, e = m.group(1), m.start(), m.end()
        if code in seen_codes:          # 同一个码在页面上出现多次（正文+纯文本副本）
            continue

        # 时间串里的数字：`20260811` `090000` 拆出来都可能凑成 6 位。
        # ⚠️ 判据必须是「码**落在**时间戳区间内」，不能用"附近有时间戳"——
        #    中转页恰恰是把时间渲染在验证码上一行，用邻近窗口会把合法码误杀
        #    （实测：页面上第一封信的码 100% 被吃掉）。
        if any(a <= s and e <= b for a, b in spans):
            continue

        # 闸门①：独占行
        ls = clean.rfind("\n", 0, s) + 1
        le = clean.find("\n", e)
        le = len(clean) if le < 0 else le
        if clean[ls:le].strip() != code:
            continue

        # 闸门②：品牌词
        window = clean[max(0, s - _BRAND_BACK):e + _BRAND_FWD].lower()
        if not any(b in window for b in _BRAND):
            continue

        seen_codes.add(code)
        prev = [x for x in stamps if x[0] < s]
        date_str, ts = (prev[-1][1], prev[-1][2]) if prev else ("", None)
        out.append({
            "sender": "muse (通用扫描)",
            "subject": f"(通用扫描) {code}",
            "body": clean[max(0, s - 200):e + 100],
            "date_str": date_str,
            "ts": ts,
            "layout": "scan",
            "otp": code,
        })

    # ★ 必须显式按时间倒序，**不能信页面顺序**。
    # 现在三家中转站都是新邮件在前，但这是运气不是契约 —— 老兜底就是靠这个
    # 运气蒙对的。没时间戳的沉到最后（宁可先试有时间窗保护的那个）。
    out.sort(key=lambda x: -(x["ts"] or 0))
    return out
