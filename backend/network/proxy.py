"""Proxy parsing with explicit compatibility entry points."""


def normalize_proxy(proxy: str | None) -> str | None:
    p = (proxy or "").strip()
    if not p:
        return None
    low = p.lower()
    if low.startswith("socks5://"):
        return "socks5h://" + p[len("socks5://"):]
    if "://" in p:
        return p
    if "@" in p:
        return f"http://{p}"
    parts = p.split(":")
    if len(parts) == 4:
        host, port, user, password = parts
        return f"http://{user}:{password}@{host}:{port}"
    if len(parts) == 2:
        host, port = parts
        return f"http://{host}:{port}"
    return f"http://{p}"
