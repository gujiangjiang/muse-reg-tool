"""Validated mailbox imports with existing all-or-nothing parsing."""
from .contracts import MailProviderError, ImportValidationError
from .registry import _PROVIDERS, get_provider_class
from .validation import validate_email


MAX_IMPORT_LINES = 5000


MAX_IMPORT_BYTES = 2 * 1024 * 1024


def parse_import_line(line: str, kind: str = "") -> dict:
    """解析一行导入文本，非法抛 ValueError（带原因）。

        kind 指定 → 只用该 provider 解析（推荐，唯一可靠的方式）
        kind 为空 → 按 line_segments 猜（仅当段数唯一时可判定）

    ⚠️ 自动识别有天然局限：Outlook 和 Gmail 都是 4 段格式，
       段数一样，猜不出来。所以 WebUI 必须让用户显式选来源，
       自动识别只当兜底。

    替代 db.parse_lines 里写死的 `if len(parts) != 4: continue`
    —— 那行会把任何非 4 段格式静默丢掉，「导入成功但列表为空」就是它。
    """
    line = (line or "").strip()
    if not line:
        raise ValueError("空行")

    if kind:
        return get_provider_class(kind).parse_line(line)

    seg_count = len(line.split("----"))
    candidates = [
        c for c in _PROVIDERS.values()
        if c.line_segments == seg_count and c.line_segments > 0
    ]
    if not candidates:
        known = sorted({
            c.line_segments for c in _PROVIDERS.values() if c.line_segments > 0
        })
        raise ValueError(
            f"{seg_count} 段格式无法识别（已知的号池格式是 {known} 段）"
        )
    if len(candidates) > 1:
        names = "/".join(c.display_name for c in candidates)
        raise ValueError(
            f"{seg_count} 段格式有多种可能（{names}），请在页面上指定邮箱来源"
        )
    return candidates[0].parse_line(line)


def parse_import_text(text: str, kind: str = "") -> list[dict]:
    """批量解析导入文本，**有一行错就整批拒绝**（抛 ImportValidationError）。

    这是"全对才写"策略：宁可让用户改完重来，也不要写进去一半
    ——写一半的结果是号池里混着不知道哪几个号没进去，对不上账。

    重复邮箱在这一步就查出来，不留给数据库主键冲突。
    """
    # kind 非法是整体性错误，不是某一行的问题 —— 先抛，
    # 免得每一行都报一遍同样的"未知邮箱来源"
    if kind:
        cls = get_provider_class(kind)
        if cls.line_segments <= 0:
            raise MailProviderError(
                f"{cls.display_name} 不支持导入号池（它自己造地址）", fatal=True
            )

    if not isinstance(text, str) or not text.strip():
        raise ImportValidationError([{"line": 0, "error": "导入内容为空"}])
    if len(text.encode("utf-8")) > MAX_IMPORT_BYTES:
        raise ImportValidationError([{"line": 0, "error": "导入内容超过 2 MiB"}])

    # 去 BOM，跳过空行和 # 注释行，但保留原始行号用于报错
    numbered = [
        (n, raw.strip())
        for n, raw in enumerate(text.replace("﻿", "", 1).splitlines(), 1)
        if raw.strip() and not raw.strip().startswith("#")
    ]
    if not numbered:
        raise ImportValidationError([{"line": 0, "error": "没有可导入的内容"}])
    if len(numbered) > MAX_IMPORT_LINES:
        raise ImportValidationError(
            [{"line": 0, "error": f"单次最多导入 {MAX_IMPORT_LINES} 行"}]
        )

    errors: list[dict] = []
    rows: list[dict] = []
    seen: set[str] = set()
    for n, line in numbered:
        try:
            row = parse_import_line(line, kind)
            em = (row.get("email") or "").lower()
            if em in seen:
                raise ValueError(f"邮箱重复: {em}")
            seen.add(em)
            rows.append(row)
        except (ValueError, MailProviderError) as e:
            errors.append({"line": n, "error": str(e)})

    if errors:
        raise ImportValidationError(errors)
    return rows
