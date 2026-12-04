"""IMAP fallback and MIME reads, preserving mailbox scan order."""
import email as _email
import email.utils as _eu
import imaplib
import re
import time
from .constants import IMAP_SCOPE, IMAP_SERVERS
from .errors import FatalOutlookMailError, _is_fatal_imap_error
from .oauth import _request_access_token
from .messages import _check_from_domain, _extract_otp_from_html
from backend.mail.logging import mail_logger
logger = mail_logger("backend.mail.providers.outlook")


def fetch_otp_via_imap(
    email_addr: str,
    refresh_token: str,
    client_id: str,
    password: str = "",
    timeout: int = 240,
    threshold_ts: float = 0,
    deadline: float = 0,
    target_email: str = "",
) -> str:
    """IMAP 轮询取 OTP（XOAUTH2 优先 + 密码兜底，双服务器轮询）。"""
    if not deadline:
        deadline = time.time() + max(60, timeout)
    if not threshold_ts:
        threshold_ts = time.time() - 300

    seen: set = set()
    cached_token: str = ""
    cached_refresh: str = refresh_token
    cached_at: float = 0.0
    use_xoauth2 = bool(client_id and refresh_token)
    use_password = bool(password)
    folders_to_scan = ["INBOX", "Junk", "Junk Email", "Spam"]
    found_folders: list[str] | None = None

    if not use_xoauth2 and not use_password:
        raise FatalOutlookMailError("无可用 IMAP 凭据")

    while time.time() < deadline:
        M = None
        try:
            # ── 刷新 access_token ──
            if use_xoauth2 and (not cached_token or time.time() - cached_at > 3000):
                try:
                    data = _request_access_token(cached_refresh, client_id, IMAP_SCOPE)
                    cached_token = data["access_token"]
                    cached_at = time.time()
                    if data.get("refresh_token"):
                        cached_refresh = data["refresh_token"]
                except FatalOutlookMailError as e:
                    logger.warning(f"[outlook-imap] XOAUTH2 token 获取失败: {e}，禁用")
                    use_xoauth2 = False
                    cached_token = ""
                    if not use_password:
                        raise
                except Exception as e:
                    logger.warning(f"[outlook-imap] XOAUTH2 token 获取异常: {e}，禁用")
                    use_xoauth2 = False
                    cached_token = ""
                    if not use_password:
                        raise

            # ── 连接 IMAP（多服务器 + 多认证方式）──
            last_err = None
            for host in IMAP_SERVERS:
                if M:
                    break
                if use_xoauth2 and cached_token:
                    try:
                        M = imaplib.IMAP4_SSL(host, 993, timeout=30)
                        auth_str = (
                            f"user={email_addr}\x01"
                            f"auth=Bearer {cached_token}\x01\x01"
                        )
                        M.authenticate("XOAUTH2", lambda x: auth_str.encode())
                    except Exception as e:
                        last_err = e
                        try:
                            M.logout()
                        except Exception:
                            pass
                        M = None
                        if _is_fatal_imap_error(e):
                            logger.info(
                                f"[outlook-imap] XOAUTH2 host={host} failed, "
                                "继续尝试其它 IMAP host"
                            )

                if not M and use_password:
                    try:
                        M = imaplib.IMAP4_SSL(host, 993, timeout=30)
                        M.login(email_addr, password)
                    except Exception as e:
                        last_err = e
                        try:
                            M.logout()
                        except Exception:
                            pass
                        M = None

            if not M:
                if last_err and _is_fatal_imap_error(last_err):
                    raise FatalOutlookMailError(f"IMAP 登录失败: {last_err}")
                raise RuntimeError(f"IMAP 连接失败: {last_err}")

            # ── 探测文件夹（首次） ──
            if found_folders is None:
                try:
                    typ, listing = M.list()
                    names_lower: dict[str, str] = {}
                    for raw in listing or []:
                        if not raw:
                            continue
                        s = (
                            raw.decode(errors="ignore")
                            if isinstance(raw, bytes)
                            else str(raw)
                        )
                        m = re.search(
                            r'"([^"]+)"\s*$', s,
                        ) or re.search(r"\s(\S+)\s*$", s)
                        if m:
                            nm = m.group(1).strip('"')
                            names_lower[nm.lower()] = nm
                    picked: list[str] = []
                    for cand in folders_to_scan:
                        real = names_lower.get(cand.lower())
                        if real and real not in picked:
                            picked.append(real)
                    for k, v in names_lower.items():
                        if (
                            any(x in k for x in ("junk", "spam", "bulk"))
                            and v not in picked
                        ):
                            picked.append(v)
                    if "INBOX" not in picked:
                        picked.insert(0, "INBOX")
                    found_folders = picked
                except Exception as e:
                    logger.warning(f"[outlook-imap] LIST 失败: {e}")
                    found_folders = list(folders_to_scan)

            # ── 扫描邮件 ──
            for folder in found_folders:
                try:
                    sel_arg = f'"{folder}"' if " " in folder else folder
                    typ, _ = M.select(sel_arg, readonly=True)
                    if typ != "OK":
                        continue
                except Exception:
                    continue
                try:
                    typ, data = M.search(None, "ALL")
                    ids = data[0].split() if data and data[0] else []
                except Exception as e:
                    logger.warning(
                        f"[outlook-imap] SEARCH 失败 folder={folder}: {e}"
                    )
                    continue
                for mid in reversed(ids[-8:]):
                    key = (folder, mid)
                    if key in seen:
                        continue
                    seen.add(key)
                    try:
                        typ, raw = M.fetch(mid, "(BODY.PEEK[])")
                        msg = _email.message_from_bytes(raw[0][1])
                    except Exception:
                        continue
                    date_str = msg.get("Date") or ""
                    try:
                        msg_ts = _eu.parsedate_to_datetime(date_str).timestamp()
                    except Exception:
                        msg_ts = 0
                    if msg_ts and msg_ts < threshold_ts:
                        continue
                    from_field = (msg.get("From") or "").lower()
                    if not _check_from_domain(from_field):
                        continue
                    if target_email:
                        to_field = (msg.get("To") or "").lower()
                        if target_email.lower() not in to_field:
                            continue
                    text_body = ""
                    for part in msg.walk():
                        if part.get_content_type() in ("text/plain", "text/html"):
                            try:
                                payload = part.get_payload(decode=True) or b""
                                text_body += payload.decode(
                                    part.get_content_charset() or "utf-8",
                                    errors="replace",
                                ) + "\n"
                            except Exception:
                                continue
                    otp = _extract_otp_from_html(text_body)
                    if otp:
                        logger.info(
                            f"[outlook-imap] {email_addr} OTP={otp} "
                            f"folder={folder!r}"
                        )
                        try:
                            M.logout()
                        except Exception:
                            pass
                        return otp
            try:
                M.logout()
            except Exception:
                pass
        except FatalOutlookMailError:
            raise
        except Exception as e:
            if _is_fatal_imap_error(e):
                raise FatalOutlookMailError(
                    f"IMAP 不可用 {email_addr}: {e}"
                ) from e
            logger.warning(f"[outlook-imap] 异常 (重试): {e}")
            if M:
                try:
                    M.logout()
                except Exception:
                    pass
        time.sleep(4)
    raise TimeoutError(f"outlook IMAP OTP timeout for {email_addr}")
