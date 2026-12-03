"""Cloudflare temporary-mail compatibility exports and manual test entry point.

Production code should use ``muse_reg.mail.providers``. Run the optional
interactive check with ``python -m muse_reg.mail.compat.cf_temp``.
"""
from __future__ import annotations

from muse_reg.mail.providers.cf_temp import (  # noqa: F401
    CFTempEmailProvider,
    _extract_otp,
    _gen_local_part,
)

__all__ = ["CFTempEmailProvider"]


if __name__ == "__main__":
    # 命令行测试：python -m muse_reg.mail.compat.cf_temp <api_url> <admin_token> <domain>
    import logging
    import sys

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if len(sys.argv) < 4:
        print("usage: python -m muse_reg.mail.compat.cf_temp <api_url> <admin_token> <domain>")
        sys.exit(2)
    p = CFTempEmailProvider(api_url=sys.argv[1], admin_token=sys.argv[2], domain=sys.argv[3])
    email = p.create_mailbox()
    print(f"创建邮箱: {email}")
    print("开始等待 OTP（120s）...")
    try:
        code = p.wait_for_otp(email, timeout=120)
        print(f"OTP: {code}")
    except TimeoutError as e:
        print(f"超时: {e}")
        sys.exit(1)
