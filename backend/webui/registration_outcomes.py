"""注册执行结果的持久化与终态事件；保留成功和失败各自的写入顺序。"""
import traceback


class RegistrationOutcomes:
    def __init__(self, run_id, email, *, pooled, db, emit_status, log):
        self.run_id, self.email = run_id, email
        self.pooled, self.db, self.emit_status, self.log = pooled, db, emit_status, log

    def success(self, result):
        db, log, email, run_id = self.db, self.log, self.email, self.run_id
        data = result.to_db_dict()
        db.save_registered(data)
        if self.pooled:
            db.mark_done(email)
        summary = {
            "email": data["email"], "status": data["status"], "stage": data["stage"],
            "account_id": data["account_id"], "own_code": data["own_code"],
            "used_invite_code": data["used_invite_code"],
            "session_token_len": len(data.get("session_token") or ""),
            "access_token_len": len(data.get("access_token") or ""),
            "ip": data.get("ip") or "", "last_error": data.get("last_error") or "",
        }
        self.emit_status(run_id, "done", summary)
        log.info(
            f"[register] ✅ 完成 email={data['email']} status={data['status']} "
            f"uid={data['account_id']} own_code={data['own_code'] or '(无)'} "
            f"hatch_sess={summary['session_token_len']}"
        )
        category = "pending_redemption" if data.get("last_error") else ""
        db.finish_run(run_id, "done", error=data.get("last_error") or "",
                      category=category, stage=data["stage"], email=data["email"])

    def flow_error(self, flow, error):
        db, log, email, run_id = self.db, self.log, self.email, self.run_id
        text, stage, category = str(error), error.stage, error.category
        real_email = flow.result.email if flow and flow.result.email else email
        if error.registered and flow is not None:
            data = flow.result.to_db_dict()
            db.save_registered(data)
            if self.pooled:
                db.mark_done(email)
            log.warning(f"[register] ⚠️ 账号已注册保留但后续受限 (status={data['status']}, stage={stage}): {text}")
        else:
            log.error(f"[register] ❌ 失败 (stage={stage}, category={category}): {text}")
            if self.pooled:
                if category in {"pre_send_network", "cancelled", "verification_timeout"}:
                    db.release_unused(email)
                    log.warning(f"[register] {email} 已释放回 available ({category})")
                else:
                    db.mark_failed(email, f"[{stage}/{category}] {text}")
        db.finish_run(run_id, "failed", text, category=category, stage=stage, email=real_email)
        self.emit_status(run_id, "error", {
            "email": real_email, "message": text, "category": category, "stage": stage,
            "registered": error.registered, "status": flow.result.status if flow else "failed",
        })

    def mail_error(self, error):
        db, log, email, run_id = self.db, self.log, self.email, self.run_id
        text = str(error)
        category = "account" if error.fatal else "pre_send_network"
        log.error(f"[register] 邮箱 Provider 错误 ({category}): {text}")
        if self.pooled:
            if error.fatal:
                db.mark_failed(email, f"[mail] {text}")
            else:
                db.release_unused(email)
        db.finish_run(run_id, "failed", text, category=category, stage="initialized", email=email)
        self.emit_status(run_id, "error", {"email": email, "message": text, "category": category, "stage": "initialized"})

    def unexpected_error(self, flow, error):
        db, log, email, run_id = self.db, self.log, self.email, self.run_id
        text = str(error)
        log.error(f"[register] 未预期异常: {text}\n{traceback.format_exc()}")
        if self.pooled:
            if flow is None:
                db.release_unused(email)
            else:
                db.mark_failed(email, f"[unknown] {text}")
        db.finish_run(run_id, "failed", text, category="unknown", stage="unknown", email=email)
        self.emit_status(run_id, "error", {"email": email, "message": text, "category": "unknown"})
