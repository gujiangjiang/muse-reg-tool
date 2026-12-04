"""注册结果的导出、测活与补兑编排；HTTP 校验由路由负责。"""
import base64
import time


def export_response(rows, fmt, *, export_formats):
    base = {
        "ok": True, "count": len(rows), "filename": fmt.filename,
        "label": fmt.label, "mode": fmt.mode, "mime": fmt.mime,
        "emails": [(row.get("email") or "") for row in rows],
    }
    if fmt.mode == "download":
        blob = export_formats.render_bytes(rows, fmt)
        return {**base, "b64": base64.b64encode(blob).decode("ascii"), "size": len(blob)}
    return {**base, "text": export_formats.render_text(rows, fmt)}


def check_live(req, *, db, check_account_live, logger):
    proxy = (req.proxy or "").strip() or None
    checked_at = time.time()
    results = {}
    pooled_new = 0
    for email in req.emails:
        cred = db.get_registered(email)
        if not cred:
            results[email] = {"status": "not_found", "label": "未找到"}
            continue
        try:
            info = check_account_live(cred, proxy=proxy, fetch_own_code=req.fetch_own_code)
        except Exception as error:
            results[email] = {"status": "error", "label": "网络错误"}
            logger.warning(f"[check_live] {email} 检测失败: {error}")
            continue
        own = info.get("own_code") or ""
        results[email] = info
        if info["status"] not in ("not_found", "no_session", "error"):
            db.update_live_check(email, {"status": info["status"], "label": info["label"], "checked_at": checked_at}, own_code=own)
            if own and req.auto_pool_own_code:
                imported = db.import_invite_codes([own], max_uses=30, source=f"check:{email}")
                pooled_new += int(imported.get("inserted") or 0)
    return {"ok": True, "results": results, "pooled_new": pooled_new}


def redeem(req, *, mode, fixed_code, db, redeem_registered_account):
    proxy = (req.proxy or "").strip() or None
    details = {}
    ok_count = 0
    fail_count = 0
    harvested = []
    for email in req.emails:
        cred = db.get_registered(email)
        if not cred:
            details[email] = {"ok": False, "reason": "not_found"}
            fail_count += 1
            continue
        code = fixed_code if mode == "single" else db.claim_invite_code()
        if not code:
            details[email] = {"ok": False, "reason": "no_available_invite_code"}
            fail_count += 1
            continue
        try:
            result = redeem_registered_account(cred, code, proxy=proxy)
        except Exception as error:
            if mode == "pool":
                db.finish_invite_code(code, False, "network_error")
            details[email] = {"ok": False, "reason": str(error)[:120]}
            fail_count += 1
            continue
        if mode == "pool":
            db.finish_invite_code(code, result["ok"] and result["reason"] == "redeemed", result["reason"])
        if result["ok"]:
            ok_count += 1
            own = result.get("own_code") or ""
            db.update_redemption(email, status="redeemed", used_code=code, own_code=own,
                                 session_token=result.get("session_token") or "", vm_id=result.get("vm_id") or "")
            db.mark_done(email)
            if own:
                harvested.append(own)
                if req.auto_pool_own_code:
                    db.import_invite_codes([own], max_uses=30, source=f"redeem:{email}")
            details[email] = {"ok": True, "reason": result["reason"], "own_code": own}
        else:
            fail_count += 1
            details[email] = {"ok": False, "reason": result["reason"]}
    return {"ok": True, "redeemed": ok_count, "failed": fail_count,
            "harvested_codes": harvested, "details": details}
