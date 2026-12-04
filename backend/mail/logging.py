"""Redact automatic mailbox codes and access material before log fan-out."""
import logging
import re
from urllib.parse import urlsplit

_CODE = re.compile(r"(?<![0-9])[0-9]{6}(?![0-9])")
_SECRET = re.compile(
    r'(?i)(["\']?(?:access_token|refresh_token|session_token|otp_code|token|jwt|admin_token)["\']?\s*[:=]\s*)'
    r'("[^"\n]*"|\'[^\'\n]*\'|[^,\s}]+)'
)
_URL = re.compile(r'https?://[^\s<>"\']+')


def redact_mail_log(message):
    text = _SECRET.sub(lambda match: match.group(1) + '"[redacted]"', str(message))

    def safe_url(match):
        try:
            parts = urlsplit(match.group())
            return f"{parts.scheme}://{parts.hostname}/[redacted]"
        except ValueError:
            return "[redacted-url]"

    return _CODE.sub("[redacted]", _URL.sub(safe_url, text))


class MailLogAdapter(logging.LoggerAdapter):
    def log(self, level, msg, *args, **kwargs):
        if self.isEnabledFor(level):
            rendered = str(msg) % args if args else str(msg)
            self.logger.log(level, redact_mail_log(rendered), **kwargs)


def mail_logger(name):
    return MailLogAdapter(logging.getLogger(name), {})
