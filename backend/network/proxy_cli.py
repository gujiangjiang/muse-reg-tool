"""Strict CLI proxy input and credential-free endpoint display."""


def mkproxy(line):
    """host:port:user:pass → http://user:pass@host:port；host:port → http://host:port；
    同时兼容已带协议前缀（http:// / socks5://）的代理行。
    """
    raw = (line or "").strip()
    if "://" in raw:
        return raw
    parts = raw.split(":")
    if len(parts) == 4:
        host, port, user, password = parts
        return f"http://{user}:{password}@{host}:{port}"
    if len(parts) == 2:
        host, port = parts
        return f"http://{host}:{port}"
    raise ValueError("proxy_line_format")


def proxy_endpoint(line):
    """仅取 host:port，用于日志（不打印凭据）。"""
    raw = (line or "").strip()
    if "://" in raw:
        rest = raw.split("://", 1)[1]
        if "@" in rest:
            rest = rest.rsplit("@", 1)[1]
        return rest
    parts = raw.split(":")
    return f"{parts[0]}:{parts[1]}" if len(parts) >= 2 else None
