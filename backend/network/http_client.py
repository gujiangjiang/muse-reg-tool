"""
HTTP 客户端 - 使用 curl_cffi 实现 TLS 指纹模拟
支持 Cloudflare 绕过，降级到 requests
"""
import logging
from typing import Optional
from backend.network.proxy import normalize_proxy as _normalize_proxy
from backend.network.tls_retry import TlsRetrySession, TLS_ERROR_MARKERS, is_tls_handshake_error

logger = logging.getLogger(__name__)

# 尝试使用 curl_cffi（推荐，自带 TLS 指纹模拟）
try:
    from curl_cffi.requests import Session as CffiSession

    _HAS_CFFI = True
    logger.debug("curl_cffi 可用，使用 TLS 指纹模拟")
except ImportError:
    _HAS_CFFI = False
    logger.debug("curl_cffi 不可用，降级到 requests")

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# 通用 UA（fallback，优先使用 fingerprint.generate_fingerprint() 生成的值）
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
)

_TLS_ERROR_MARKERS = TLS_ERROR_MARKERS
_is_tls_handshake_error = is_tls_handshake_error


class _TlsRetrySession(TlsRetrySession):
    """Compatibility wrapper preserving HTTP-client retry policy."""
    def __init__(self, inner, retries=2, backoff=1.5):
        super().__init__(inner, retries=retries, backoff=backoff, logger=logger,
                         message="TLS 瞬断，%.1fs 后原 session 重试 (%d/%d): %s")

    def __iter__(self):
        return iter(object.__getattribute__(self, "_inner"))

    _call_with_retry = TlsRetrySession._call

    def put(self, *args, **kwargs):
        return self._call_with_retry("put", *args, **kwargs)


def normalize_proxy(proxy: Optional[str]) -> Optional[str]:
    if (proxy or "").strip().lower().startswith("socks5://"):
        logger.info("代理协议已标准化: socks5:// -> socks5h://")
    return _normalize_proxy(proxy)


def create_http_session(
    proxy: Optional[str] = None,
    impersonate: str = "chrome142",
    user_agent: Optional[str] = None,
):
    """
    创建 HTTP 会话。优先使用 curl_cffi 模拟浏览器 TLS 指纹，
    不可用时降级到 requests。
    """
    normalized_proxy = normalize_proxy(proxy)
    if _HAS_CFFI:
        session = CffiSession(impersonate=impersonate)
        # 使用显式配置，避免被系统 HTTP(S)_PROXY 隐式污染。
        session.trust_env = False
        if normalized_proxy:
            session.proxies = {"https": normalized_proxy, "http": normalized_proxy}
        else:
            # 显式设置空代理，覆盖系统环境变量 (trust_env=False 对 libcurl 不够)
            session.proxies = {"https": "", "http": ""}
        return _TlsRetrySession(session)
    else:
        session = requests.Session()
        session.trust_env = False
        retry = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "POST"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        if normalized_proxy:
            session.proxies = {"https": normalized_proxy, "http": normalized_proxy}
        session.headers["User-Agent"] = user_agent or USER_AGENT
        return session
