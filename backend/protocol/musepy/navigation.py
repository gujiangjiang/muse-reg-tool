"""Existing navigation site classification."""


def _registrable_domain(host: str) -> str:
    parts = (host or "").lower().split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else (host or "").lower()


def _compute_sec_fetch_site(prev_host: str | None, next_host: str | None) -> str:
    if not prev_host:
        return "none"
    p = prev_host.lower()
    n = (next_host or "").lower()
    if p == n:
        return "same-origin"
    if _registrable_domain(p) == _registrable_domain(n):
        return "same-site"
    return "cross-site"
