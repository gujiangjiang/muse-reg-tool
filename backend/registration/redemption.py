"""Existing single/pool/skip redemption steps."""
import logging
from backend.protocol.musepy.client import MuseClient
logger = logging.getLogger("muse.flow")


def _handle_redemption(self, client: MuseClient) -> None:
    mode = self.redeem_mode
    if mode == "single" and not self.invite_code:
        mode = "none"

    if mode == "none":
        self.result.status = "activated" if self.result.is_live else "registered_pending_redemption"
        self.result.own_code_status = "skipped"
        self.result.redeem_reason = "skipped"
        logger.info("[10/10] 未开启邀请码兑换，已完成账号注册与会话激活")
        return

    if mode == "single":
        code = self.invite_code
        self._phase("redeem", f"[10/10] 兑换指定邀请码: {code}...")
        ok, reason = client.redeem(code)
        self.result.redeem_reason = reason
        if ok or reason == "already_redeemed":
            self.result.used_invite_code = code
            self.result.status = "redeemed"
            self._phase("own_code", "       兑换成功，正在提取本账号专属邀请码...")
            own = client.scratch_code() or ""
            self.result.own_code = own
            self.result.own_code_status = "available" if own else "pending"
            logger.info(f"       自有邀请码 = {own or '(暂未分配)'}")
            if own and self.on_own_code:
                self.on_own_code(own, self.result.email)
        else:
            self.result.status = "registered_pending_redemption"
            self.result.last_error = f"redemption_unverified:{reason}"
            logger.warning(f"       邀请码 {code} 兑换未成功: {reason}（账号本身已激活保留）")
            if self.finish_pool_code:
                self.finish_pool_code(code, False, reason)
        return

    # mode == "pool"：从邀请码池取码，若遇 used_up / invalid 自动标记并换下一个码重试（最多 5 次）
    if not self.claim_pool_code:
        self.result.status = "activated" if self.result.is_live else "registered_pending_redemption"
        self.result.redeem_reason = "pool_not_configured"
        return

    for attempt in range(1, 6):
        code = self.claim_pool_code()
        if not code:
            self.result.status = "registered_pending_redemption"
            self.result.redeem_reason = "redemption_code_unavailable"
            self.result.last_error = "redemption_code_unavailable"
            logger.warning("[10/10] 邀请码池已无可用邀请码，跳过兑换（账号已保留，可稍后在结果页补兑）")
            return

        self._phase("redeem", f"[10/10] 从邀请码池取码兑换 ({attempt}): {code}...")
        try:
            ok, reason = client.redeem(code)
        except Exception as exc:
            if self.finish_pool_code:
                self.finish_pool_code(code, False, "network_error")
            raise exc

        self.result.redeem_reason = reason
        if ok:
            if self.finish_pool_code:
                self.finish_pool_code(code, True, "redeemed")
            self.result.used_invite_code = code
            self.result.status = "redeemed"
            self._phase("own_code", "       兑换成功，正在提取本账号专属邀请码...")
            own = client.scratch_code() or ""
            self.result.own_code = own
            self.result.own_code_status = "available" if own else "pending"
            logger.info(f"       自有邀请码 = {own or '(暂未分配)'}")
            if own and self.on_own_code:
                self.on_own_code(own, self.result.email)
            return

        if self.finish_pool_code:
            self.finish_pool_code(code, False, reason)

        if reason == "already_redeemed":
            self.result.status = "redeemed"
            own = client.scratch_code() or ""
            self.result.own_code = own
            self.result.own_code_status = "available" if own else "pending"
            return

        if reason in ("used_up", "invalid"):
            logger.warning(f"       池中邀请码 {code} 状态={reason}，自动标记淘汰并换下一个码...")
            continue

        self.result.status = "registered_pending_redemption"
        self.result.last_error = f"redemption_unverified:{reason}"
        logger.warning(f"       兑换未通过 ({reason})，账号已激活保留")
        return

    self.result.status = "registered_pending_redemption"
    self.result.last_error = "pool_codes_exhausted_retries"
