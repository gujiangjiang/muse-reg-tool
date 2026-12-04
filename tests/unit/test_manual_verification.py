"""人工验证码的协议契约、重试和完整注册流程（不联网）。"""
import json
from unittest.mock import MagicMock

import pytest

from backend.protocol.musepy.client import MuseAuthError, MuseClient, parse_two_factor_methods
from backend.registration.flow import MuseFlow, MuseFlowError


def method(kind="TOTP", length=6):
    return {"method_id": f"method-{kind}", "method_type": kind,
            "label": f"Test {kind}", "code_length": length}


def authenticated():
    return {"auth_meta_session": {"frl_access_token": "offline-access", "frl_account_id": "offline-id"}}


@pytest.fixture
def protocol(monkeypatch):
    client = MagicMock()
    client.restart.return_value = "offline-csrf"
    client.tos_content_version = "test-tos"
    client.confirm_otp.return_value = {"registration_state": "completion_required"}
    client.register_completion.return_value = authenticated()
    client.confirm_two_factor.return_value = authenticated()
    client.session_cookie.return_value = "offline-session"
    client.activate_session.return_value = {"resolved_destination": "main_app"}
    client.is_live.return_value = True
    monkeypatch.setattr("backend.registration.flow.MuseClient", lambda **kwargs: client)
    monkeypatch.setattr("backend.registration.flow.time.sleep", lambda seconds: None)
    return client


def make_flow(**kwargs):
    return MuseFlow(resolve_ip=False, send_caa=False, send_falco=False, redeem_mode="none", **kwargs)


def test_custom_email_registers_without_mail_provider(protocol):
    prompts = []

    def request(kind, details):
        prompts.append((kind, details))
        return {"action": "code", "code": "012345"}

    result = make_flow(manual_otp=True, request_verification=request).run_register(email="custom@example.test")
    assert result.registered and result.status == "activated"
    assert prompts[0][0] == "email_otp"
    protocol.send_otp.assert_called_once_with("custom@example.test")
    protocol.confirm_otp.assert_called_once_with("012345")
    protocol.close.assert_called_once()


def test_bad_email_code_can_be_retried_and_resent_in_same_session(protocol, caplog):
    protocol.confirm_otp.side_effect = [MuseAuthError("confirm-otp", 400, "invalidCode"),
                                      {"registration_state": "completion_required"}]
    responses = iter([{"action": "code", "code": "111111"}, {"action": "resend"},
                      {"action": "code", "code": "222222"}])
    prompts = []

    def request(kind, details):
        prompts.append(details)
        return next(responses)

    result = make_flow(manual_otp=True, request_verification=request).run_register(email="retry@example.test")
    assert result.registered
    assert "剩余 2 次" in prompts[1]["message"]
    assert protocol.send_otp.call_count == 2
    protocol.restart.assert_called_once()
    assert "111111" not in caplog.text and "222222" not in caplog.text


@pytest.mark.parametrize("kind,length,code", [("TOTP", 6, "123456"), ("SMS", 6, "654321"),
                                               ("RECOVERY_CODES", 8, "ab12cd34"), ("ADMIN_CODES", 8, "ad12cd34")])
def test_two_factor_authenticates_existing_account_without_register_completion(protocol, kind, length, code):
    chosen = method(kind, length)
    other = method("ADMIN_CODES")
    protocol.confirm_otp.return_value = {"registration_state": "two_factor_required",
                                       "two_factor_methods": [other, chosen]}
    protocol.confirm_two_factor.side_effect = [MuseAuthError("two-factor", 400, "invalidCode"), authenticated()]
    prompts = []

    def request(prompt_kind, details):
        prompts.append((prompt_kind, details))
        if prompt_kind == "two_factor_method":
            return {"action": "select_method", "method_id": chosen["method_id"]}
        return {"action": "code", "code": "012345" if prompt_kind == "email_otp" else code}

    result = make_flow(manual_otp=True, request_verification=request).run_register(email="existing@example.test")
    assert result.registered and result.access_token == "offline-access"
    assert [p[0] for p in prompts] == ["email_otp", "two_factor_method", "two_factor", "two_factor"]
    assert "剩余 2 次" in prompts[-1][1]["message"]
    protocol.confirm_two_factor.assert_called_with(chosen["method_id"], code)
    assert protocol.send_two_factor_code.call_count == (1 if kind == "SMS" else 0)
    protocol.register_completion.assert_not_called()


@pytest.mark.parametrize("wait_result", [None, "999999"])
def test_automatic_otp_falls_back_to_manual_on_timeout_or_invalid_code(protocol, wait_result):
    mail = MagicMock()
    mail.create_mailbox.return_value = "pool@example.test"
    if wait_result is None:
        mail.wait_for_otp.side_effect = TimeoutError()
    else:
        mail.wait_for_otp.return_value = wait_result
        protocol.confirm_otp.side_effect = [MuseAuthError("confirm-otp", 400, "invalidCode"),
                                          {"registration_state": "completion_required"}]
    prompts = []

    def request(kind, details):
        prompts.append(kind)
        return {"action": "code", "code": "012345"}

    assert make_flow(request_verification=request).run_register(mail).registered
    assert prompts == ["email_otp"]


def test_automatic_otp_success_needs_no_manual_input(protocol):
    mail = MagicMock()
    mail.create_mailbox.return_value = "auto@example.test"
    mail.wait_for_otp.return_value = "012345"
    request = MagicMock(side_effect=AssertionError("自动收码成功无需人工验证"))
    assert make_flow(request_verification=request).run_register(mail).registered
    request.assert_not_called()


def test_batch_two_factor_fails_without_waiting_for_input(protocol):
    mail = MagicMock()
    mail.create_mailbox.return_value = "batch@example.test"
    mail.wait_for_otp.return_value = "012345"
    protocol.confirm_otp.return_value = {"registration_state": "two_factor_required", "two_factor_methods": [method()]}
    with pytest.raises(MuseFlowError) as error:
        make_flow().run_register(mail)
    assert error.value.category == "two_factor_required"
    protocol.register_completion.assert_not_called()


def test_manual_timeout_keeps_specific_stage(protocol):
    request = MagicMock(side_effect=TimeoutError())
    with pytest.raises(MuseFlowError) as error:
        make_flow(manual_otp=True, request_verification=request).run_register(email="timeout@example.test")
    assert error.value.category == "verification_timeout"
    assert error.value.stage == "wait_otp"
    protocol.close.assert_called_once()


def test_unknown_or_security_key_only_methods_are_rejected(protocol):
    protocol.confirm_otp.return_value = {"registration_state": "two_factor_required",
                                       "two_factor_methods": [method("SECURITY_KEY")]}
    with pytest.raises(MuseFlowError) as error:
        make_flow(manual_otp=True, request_verification=lambda *args: {"action": "code", "code": "123456"}).run_register(
            email="key@example.test")
    assert error.value.category == "two_factor_unsupported"


def test_three_bad_codes_stop_retrying(protocol):
    protocol.confirm_otp.side_effect = MuseAuthError("confirm-otp", 400, "invalidCode")
    with pytest.raises(MuseFlowError) as error:
        make_flow(manual_otp=True, request_verification=lambda *args: {"action": "code", "code": "123456"}).run_register(
            email="bad@example.test")
    assert error.value.category == "server_rejected"
    assert protocol.confirm_otp.call_count == 3


def test_two_factor_http_contract_and_error_redaction():
    client = MuseClient()
    session = MagicMock()
    client.s = session
    response = session.post.return_value
    response.status_code = 200
    response.json.return_value = {"registration_state": "completion_required", "requires_name": False,
                                  "tos": {"content_version": "two-factor-tos"}}
    client.csrf = "offline-csrf"
    client.send_two_factor_code("sms-method")
    args, kwargs = session.post.call_args
    assert args[0].endswith("/api/auth/native/two-factor-send-code")
    assert json.loads(kwargs["data"]) == {"method_id": "sms-method"}
    client.confirm_two_factor("totp-method", "012345")
    args, kwargs = session.post.call_args
    assert args[0].endswith("/api/auth/native/two-factor")
    assert json.loads(kwargs["data"]) == {"method_id": "totp-method", "code": "012345", "remember_device": True}
    assert kwargs["headers"]["X-Hatch-CSRF-Token"] == "offline-csrf"
    assert client.requires_name is False and client.tos_content_version == "two-factor-tos"
    response.status_code = 400
    response.json.return_value = {"type": "invalidCode", "detail": "echo code 012345"}
    with pytest.raises(MuseAuthError) as error:
        client.confirm_two_factor("totp-method", "012345")
    assert error.value.error_type == "invalidCode" and "012345" not in str(error.value)
    client.close()


def test_two_factor_method_parser_rejects_malformed_metadata():
    assert parse_two_factor_methods({"two_factor_methods": [None, {}, method("UNKNOWN"),
                                                           method(length=True), method(length=17), method()]}) == [method()]
