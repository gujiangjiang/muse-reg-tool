"""单次注册的阶段编排；Flow 持有配置、结果与回调，协议客户端按次注入。"""
import logging
import random
import time
import uuid

from backend.protocol.musepy.errors import MuseAuthError, MuseError

from .errors import MuseFlowError

logger = logging.getLogger("muse.flow")


class RegistrationOrchestrator:
    def __init__(self, flow, *, client_factory, resolve_exit_ip, is_transport, pre_send_stages, caa, falco):
        self.flow = flow
        self.client_factory = client_factory
        self.resolve_exit_ip = resolve_exit_ip
        self.is_transport = is_transport
        self.pre_send_stages = pre_send_stages
        self.caa, self.falco = caa, falco
        self.stage = "initialized"
        self.client = None
        self.funnel = None
        self.falco_sid = None

    def phase(self, stage, message):
        self.stage = stage
        self.flow._phase(stage, message)

    def run(self, mail_provider=None, *, email=""):
        flow = self.flow
        try:
            email = email or mail_provider.create_mailbox()
            flow.result.email = email
            logger.info(f"[0/10] 分配邮箱: {email} (指纹={flow.impersonate}, 语言={flow.lang})")
            self.check_exit_ip()
            self.client = self.client_factory(proxy=flow.proxy, impersonate=flow.impersonate, lang=flow.lang)
            self.bootstrap()
            confirm_data = self.verify_email(mail_provider, email)
            token = self.complete_account(confirm_data)
            self.activate_account(token)
            flow._handle_redemption(self.client)
            flow.result.session_token = self.client.session_cookie("hatch_sess") or flow.result.session_token
            return flow.result
        except MuseFlowError:
            raise
        except MuseError as exc:
            self.raise_protocol_error(exc)
        except Exception as exc:
            self.raise_unexpected_error(exc)
        finally:
            if self.client is not None:
                self.client.close()

    def check_exit_ip(self):
        flow = self.flow
        if not flow.resolve_ip:
            return
        self.phase("ip_check", "[1/10] 检测当前出口 IP...")
        try:
            ip = self.resolve_exit_ip(flow.proxy, impersonate=flow.impersonate)
        except Exception as exc:
            raise MuseFlowError(f"出口 IP 检测失败（代理不可达）: {exc}",
                                stage=self.stage, category="pre_send_network") from exc
        if flow.proxy and not ip:
            raise MuseFlowError("代理出口 IP 解析为空，请检查代理连通性",
                                stage=self.stage, category="pre_send_network")
        flow.result.ip = ip or ""
        logger.info(f"       出口 IP = {ip or '直连/未知'}")

    def bootstrap(self):
        flow, client = self.flow, self.client
        self.phase("bootstrap", "[2/10] 打开 muse.ai 首页获取初始 Cookie...")
        client.open_home()
        self.falco_sid = str(uuid.uuid4())
        if flow.send_falco:
            self.falco.send(client.s, client.fp, client.lang, self.falco_sid, [
                self.falco.perf("https://muse.ai/"),
                self.falco.interaction(
                    getattr(client, "home_url", "https://muse.ai/"),
                    "page_load", "app_root", "hatch_page_load",
                    meta={"surface": "app_load"}, locale=flow.lang,
                ),
            ])
        self.phase("restart", "[3/10] 初始化注册流程 POST /api/auth/native/restart...")
        flow.result.csrf_token = client.restart()
        self.funnel = self.caa.Caa(client.fp, client.lang, waterfall_id=getattr(client, "waterfall_id", None)) if flow.send_caa else None
        if self.funnel:
            self.funnel.page_shown(client.s)
            time.sleep(random.uniform(1.2, 2.0))
            self.funnel.focus(client.s)
            time.sleep(random.uniform(0.4, 0.7))
            self.funnel.continue_clicked(client.s)
            self.funnel.registration_start(client.s)

    def verify_email(self, mail_provider, email):
        flow, client, funnel = self.flow, self.client, self.funnel
        self.phase("send_otp", f"[4/10] 发送验证码邮件 -> {email}...")
        sent_at = time.time()
        client.send_otp(email)
        if flow.manual_otp:
            confirm_data = flow._manual_email_verification(client, sent_at)
        else:
            self.phase("wait_otp", f"[5/10] 等待邮箱 6 位验证码 (超时 {flow.otp_timeout}s)...")
            try:
                otp_code = mail_provider.wait_for_otp(email, timeout=flow.otp_timeout, issued_after=sent_at)
            except TimeoutError:
                otp_code = None
            if not otp_code:
                if flow.request_verification is None:
                    raise MuseFlowError(f"OTP 等待超时 ({flow.otp_timeout}s)",
                                        stage=self.stage, category="otp_timeout")
                confirm_data = flow._manual_email_verification(
                    client, sent_at, message="自动收码超时，可手动输入邮箱验证码继续",
                )
            else:
                logger.info("       已收到邮箱验证码")
                if funnel:
                    funnel.otp_typed(client.s)
                self.phase("confirm_otp", "[6/10] 校验验证码 POST /api/auth/native/confirm-otp...")
                try:
                    confirm_data = client.confirm_otp(otp_code)
                except MuseAuthError as exc:
                    if exc.error_type != "invalidCode" or flow.request_verification is None:
                        raise
                    confirm_data = flow._manual_email_verification(
                        client, sent_at, message="自动获取的验证码无效，请手动输入最新验证码",
                    )
        self.stage = "two_factor" if confirm_data.get("registration_state") == "two_factor_required" else "confirm_otp"
        confirm_data = flow._two_factor_verification(client, confirm_data)
        logger.info(
            f"       OTP 校验通过 (tos={client.tos_content_version or 'default'}, "
            f"state={confirm_data.get('registration_state')})"
        )
        return confirm_data

    def complete_account(self, confirm_data):
        flow, client, funnel = self.flow, self.client, self.funnel
        authenticated = bool((confirm_data.get("auth_meta_session") or {}).get("frl_access_token"))
        if confirm_data.get("registration_state") in {"account_selection_required", "reactivation_required"}:
            raise MuseFlowError("此账号需要在原站选择账号或恢复账号后再继续",
                                stage=self.stage, category="additional_verification_required")
        if funnel and not authenticated:
            funnel.otp_success(client.s)
            funnel.birthday_start(client.s)
            time.sleep(random.uniform(2.5, 3.5))
            funnel.birthday_next(client.s)
        elif not authenticated:
            time.sleep(random.uniform(1.2, 2.0))
        self.phase("completion", "[7/10] 已有账号认证完成，保存账号会话..." if authenticated else
                   f"[7/10] 提交注册资料: {flow.last_name} {flow.first_name} ({flow.date_of_birth})...")
        try:
            comp_data = confirm_data if authenticated else client.register_completion(
                flow.date_of_birth, flow.first_name, flow.last_name
            )
        except MuseError as comp_exc:
            if "403" in str(comp_exc) and flow.resolve_ip:
                try:
                    ip_now = client.s.get("https://api.ipify.org", timeout=10).text.strip()
                    if ip_now and flow.result.ip and ip_now != flow.result.ip:
                        logger.warning(f"       ⚠️ 检测到会话中途出口 IP 发生漂移: {flow.result.ip} -> {ip_now}")
                    else:
                        logger.info(f"       当前提交时出口 IP 仍为: {ip_now or '未知'}")
                except Exception:
                    pass
            raise comp_exc
        auth_meta = comp_data.get("auth_meta_session") or {}
        token = auth_meta.get("frl_access_token") or ""
        uid = auth_meta.get("frl_account_id") or ""
        if not token:
            raise MuseFlowError("register-completion 未返回 frl_access_token",
                                stage=self.stage, category="server_rejected")
        flow.result.registered = True
        flow.result.account_id = str(uid)
        flow.result.access_token = token
        flow.result.session_token = client.session_cookie("hatch_sess") or ""
        flow.result.status = "registered_unactivated"
        logger.info(f"       账号验证成功! account_id={uid}, hatch_sess长度={len(flow.result.session_token)}")
        if flow.on_early_save:
            try:
                flow.on_early_save(flow.result)
            except Exception as save_exc:
                logger.warning(f"早落盘异常 (不影响主流程): {save_exc}")
        if funnel:
            if not authenticated:
                funnel.create_success(client.s, uid)
            funnel.login_success(client.s, uid)
        if flow.send_falco:
            self.falco.send(client.s, client.fp, client.lang, self.falco_sid, [
                self.falco.perf("https://muse.ai/"),
                self.falco.interaction(
                    "https://muse.ai/", "page_load", "main_app", "page_load", locale=flow.lang,
                ),
            ])
        return token

    def activate_account(self, token):
        flow, client = self.flow, self.client
        self.phase("session_bootstrap", "[8/10] 会话引导 session bootstrap & 解析动态披露...")
        onboarding = client.activate_session(token)
        flow.result.session_token = client.session_cookie("hatch_sess") or flow.result.session_token
        flow.result.resolved_destination = onboarding.get("resolved_destination") or ""
        flow.result.disclosure_version = onboarding.get("disclosure_version") or ""
        logger.info(f"       引导成功: destination={flow.result.resolved_destination}, disclosure={flow.result.disclosure_version}")
        self.phase("accept_tos", "[9/10] 激活会话 POST /api/hatch/accept-tos...")
        client.accept_tos(onboarding)
        flow.result.session_token = client.session_cookie("hatch_sess") or flow.result.session_token
        self.phase("wake", "[9.5/10] 唤醒云端 VM (wake_trigger=mount) & 校验 Hatch 权限...")
        vm_id = client.wake_vm()
        if vm_id:
            flow.result.device_id = vm_id
            logger.info(f"       VM 唤醒成功: vm_id={vm_id}")
        else:
            logger.warning("       未从页面提取到 vmId（若需兑换邀请码可能受影响）")
        self.stage = "sharing"
        client.stateful_sharing()
        self.stage = "invite"
        flow.result.is_live = client.is_live()
        logger.info(f"       Hatch 存活校验: {'200 有效活号' if flow.result.is_live else '401/403 未就绪'}")

    def capture_error(self, error):
        flow = self.flow
        if self.stage in {"send_otp", "wait_otp", "confirm_otp", "two_factor"}:
            self.stage = flow.result.stage
        flow.result.stage = self.stage
        flow.result.last_error = str(error)
        if self.client is not None:
            flow.result.session_token = self.client.session_cookie("hatch_sess") or flow.result.session_token

    def raise_protocol_error(self, error):
        self.capture_error(error)
        flow, text, stage = self.flow, str(error), self.stage
        if "region_waitlist" in text:
            flow.result.status = "registered_waitlist"
            raise MuseFlowError(
                "地区受限 (region_waitlist)：账号已注册保留，但出口节点非免绑卡开放区（建议使用日本 JP 节点）",
                stage=stage, category="region_waitlist", registered=flow.result.registered,
            ) from error
        if stage in self.pre_send_stages and self.is_transport(error):
            raise MuseFlowError(text, stage=stage, category="pre_send_network", registered=False) from error
        category = "server_rejected" if text.startswith(
            ("restart ", "send-otp ", "confirm-otp ", "two-factor ", "two-factor-send-code ",
             "register-completion ", "accept-tos ")
        ) else "protocol_error"
        raise MuseFlowError(text, stage=stage, category=category, registered=flow.result.registered) from error

    def raise_unexpected_error(self, error):
        self.capture_error(error)
        flow, stage = self.flow, self.stage
        if self.is_transport(error):
            category = "pre_send_network" if stage in self.pre_send_stages else "post_send_network"
            raise MuseFlowError(f"网络传输异常 ({stage}): {error}", stage=stage,
                                category=category, registered=flow.result.registered) from error
        raise MuseFlowError(f"{type(error).__name__} ({stage}): {error}", stage=stage,
                            category="failed", registered=flow.result.registered) from error
