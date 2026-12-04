"""Graph polling and mailbox folder reads."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from .constants import GRAPH_SCOPE, GRAPH_BASE, GRAPH_FOLDERS
from .errors import FatalOutlookMailError
from .oauth import _request_access_token
from .messages import _check_from_domain, _extract_otp_from_html
from backend.mail.logging import mail_logger
logger = mail_logger("backend.mail.providers.outlook")


def fetch_otp_via_graph(
    email_addr: str,
    refresh_token: str,
    client_id: str,
    timeout: int = 240,
    threshold_ts: float = 0,
    deadline: float = 0,
    target_email: str = "",
) -> str:
    """Graph API 轮询取 OTP。成功返回 6 位 OTP，认证失败抛 FatalOutlookMailError。"""
    if not deadline:
        deadline = time.time() + max(60, timeout)
    if not threshold_ts:
        threshold_ts = time.time() - 300

    data = _request_access_token(refresh_token, client_id, GRAPH_SCOPE)
    access_token = data["access_token"]
    cached_refresh = data.get("refresh_token", refresh_token)
    token_refreshed = False

    seen: set = set()

    while time.time() < deadline:
        for folder in GRAPH_FOLDERS:
            try:
                messages = _graph_list_messages(
                    access_token,
                    folder,
                    timeout=max(1.0, min(8.0, deadline - time.time())),
                )
            except urllib.error.HTTPError as e:
                if e.code == 401 and not token_refreshed:
                    try:
                        data = _request_access_token(
                            cached_refresh, client_id, GRAPH_SCOPE,
                        )
                        access_token = data["access_token"]
                        if data.get("refresh_token"):
                            cached_refresh = data["refresh_token"]
                        token_refreshed = True
                        messages = _graph_list_messages(
                            access_token,
                            folder,
                            timeout=max(1.0, min(8.0, deadline - time.time())),
                        )
                    except FatalOutlookMailError:
                        raise
                    except urllib.error.HTTPError as e2:
                        if e2.code in (401, 403):
                            raise FatalOutlookMailError(
                                f"Graph API no mail permission HTTP {e2.code}"
                            ) from e2
                        logger.debug(f"[outlook-graph] {folder} HTTP {e2.code}")
                        continue
                    except Exception:
                        continue
                elif e.code in (400, 401, 403):
                    raise FatalOutlookMailError(
                        f"Graph API 无权限: HTTP {e.code}"
                    )
                else:
                    logger.debug(f"[outlook-graph] {folder} HTTP {e.code}")
                    continue
            except Exception as e:
                logger.debug(f"[outlook-graph] {folder} 请求异常: {e}")
                continue

            for msg in messages:
                msg_id = msg.get("id", "")
                if not msg_id or msg_id in seen:
                    continue
                seen.add(msg_id)

                received = msg.get("receivedDateTime", "")
                try:
                    dt = datetime.fromisoformat(received.replace("Z", "+00:00"))
                    msg_ts = dt.timestamp()
                except Exception:
                    msg_ts = 0
                if msg_ts and msg_ts < threshold_ts:
                    continue

                from_obj = msg.get("from") or {}
                from_addr = (from_obj.get("emailAddress") or {}).get("address", "")
                if not _check_from_domain(from_addr):
                    continue

                if target_email:
                    to_list = msg.get("toRecipients") or []
                    to_addrs = [
                        (r.get("emailAddress") or {}).get("address", "").lower()
                        for r in to_list
                    ]
                    if target_email.lower() not in to_addrs:
                        continue

                body_content = ""
                body_obj = msg.get("body") or {}
                if body_obj:
                    body_content = body_obj.get("content", "")
                if not body_content:
                    body_content = msg.get("bodyPreview", "")

                otp = _extract_otp_from_html(body_content)
                if otp:
                    logger.info(
                        f"[outlook-graph] {email_addr} OTP={otp} folder={folder}"
                    )
                    return otp

        token_refreshed = False
        time.sleep(4)

    raise TimeoutError(f"outlook Graph OTP timeout for {email_addr}")


def _graph_list_messages(access_token: str, folder: str, timeout: float = 15) -> list:
    params = urllib.parse.urlencode({
        "$top": "15",
        "$orderby": "receivedDateTime DESC",
        "$select": "id,subject,bodyPreview,body,receivedDateTime,from,toRecipients",
    })
    url = f"{GRAPH_BASE}/me/mailFolders/{folder}/messages?{params}"
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    value = data.get("value") or []
    return value if isinstance(value, list) else []
