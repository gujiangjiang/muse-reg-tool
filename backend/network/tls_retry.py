"""Retry transient TLS handshakes on the original session only."""
import time

TLS_ERROR_MARKERS = ("curl: (35)", "tls connect error", "openssl_internal", "sslerror")


def is_tls_handshake_error(exc):
    return any(marker in str(exc).lower() for marker in TLS_ERROR_MARKERS)


class TlsRetrySession:
    def __init__(self, inner, *, retries, backoff, logger, message):
        for key, value in {"_inner": inner, "_retries": max(0, int(retries)),
                           "_backoff": float(backoff), "_logger": logger, "_message": message}.items():
            object.__setattr__(self, key, value)

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_inner"), name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_inner"), name, value)

    def _call(self, method, *args, **kwargs):
        inner = object.__getattribute__(self, "_inner")
        retries = object.__getattribute__(self, "_retries")
        backoff = object.__getattribute__(self, "_backoff")
        logger = object.__getattribute__(self, "_logger")
        message = object.__getattribute__(self, "_message")
        fn = getattr(inner, method)
        for attempt in range(retries + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as exc:
                if not is_tls_handshake_error(exc) or attempt >= retries:
                    raise
                wait = backoff * (attempt + 1)
                url = args[0] if args else kwargs.get("url", "?")
                logger.warning(message, wait, attempt + 1, retries, str(url)[:80])
                time.sleep(wait)

    def get(self, *args, **kwargs):
        return self._call("get", *args, **kwargs)

    def post(self, *args, **kwargs):
        return self._call("post", *args, **kwargs)
