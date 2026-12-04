"""Existing mailbox address validation rules."""


def validate_email(email: str) -> None:
    """基础邮箱格式校验，不合法抛 ValueError。

    只挡明显错的（没 @ / 多个 @ / 域名没点 / 带空格），
    不做 RFC 全量校验 —— 真正能不能收信要跑起来才知道。
    """
    em = (email or "").strip()
    if not em:
        raise ValueError("邮箱为空")
    if len(em) > 320:
        raise ValueError("邮箱过长")
    if em.count("@") != 1:
        raise ValueError(f"邮箱格式错误: {em[:60]}")
    local, domain = em.rsplit("@", 1)
    if not local or not domain or "." not in domain:
        raise ValueError(f"邮箱格式错误: {em[:60]}")
    if any(ch.isspace() for ch in em):
        raise ValueError(f"邮箱含空格: {em[:60]}")
