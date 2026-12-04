"""阶段重构保留早保存、错误归类、单会话埋点与关闭顺序。"""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.registration.flow import MuseFlow, MuseFlowError, MuseError


def stage_harness(monkeypatch, failure=None):
    calls = []
    client = SimpleNamespace(fp='chrome142', lang='ja', s=object(), waterfall_id='waterfall',
                             tos_content_version=None, home_url='https://muse.ai/')
    defaults = {
        'open_home': None, 'restart': 'csrf', 'send_otp': {},
        'confirm_otp': {'registration_state': 'completion_required'},
        'register_completion': {'auth_meta_session': {'frl_access_token': 'access', 'frl_account_id': 'uid'}},
        'activate_session': {'resolved_destination': 'main_app', 'disclosure_version': 'dynamic'},
        'accept_tos': None, 'wake_vm': 'vm', 'stateful_sharing': None, 'is_live': True,
        'close': None,
    }
    for operation, result in defaults.items():
        def invoke(*args, _operation=operation, _result=result, **kwargs):
            calls.append(_operation)
            if failure and failure[0] == _operation:
                raise failure[1]
            return _result
        setattr(client, operation, Mock(side_effect=invoke))
    client.session_cookie = Mock(return_value='session')
    factory = Mock(return_value=client)
    monkeypatch.setattr('backend.registration.flow.MuseClient', factory)
    monkeypatch.setattr('backend.registration.flow.time.sleep', lambda _: None)
    mail = SimpleNamespace(create_mailbox=lambda: 'offline@example.test', wait_for_otp=lambda *args, **kwargs: '012345')
    flow = MuseFlow(resolve_ip=False, send_caa=False, send_falco=False, redeem_mode='none',
                    on_early_save=lambda result: calls.append(('early_save', result.status, result.account_id)))
    return flow, mail, client, calls, factory


@pytest.mark.parametrize('operation,error,stage,category,registered', [
    ('open_home', ConnectionError('offline network'), 'bootstrap', 'pre_send_network', False),
    ('restart', MuseError('restart 403: denied'), 'restart', 'server_rejected', False),
    ('send_otp', ConnectionError('offline network'), 'send_otp', 'post_send_network', False),
    ('confirm_otp', MuseError('confirm-otp 400: denied'), 'confirm_otp', 'server_rejected', False),
    ('register_completion', MuseError('register-completion 403: denied'), 'completion', 'server_rejected', False),
    ('activate_session', MuseError('region_waitlist'), 'session_bootstrap', 'region_waitlist', True),
    ('accept_tos', MuseError('accept-tos 403: denied'), 'accept_tos', 'server_rejected', True),
    ('wake_vm', ConnectionError('offline network'), 'wake', 'post_send_network', True),
    ('stateful_sharing', ConnectionError('offline network'), 'sharing', 'post_send_network', True),
    ('is_live', RuntimeError('offline failure'), 'invite', 'failed', True),
])
def test_stage_error_keeps_credentials_and_closes_once(monkeypatch, operation, error, stage, category, registered):
    flow, mail, client, calls, factory = stage_harness(monkeypatch, (operation, error))
    with pytest.raises(MuseFlowError) as caught:
        flow.run_register(mail)
    assert (caught.value.stage, caught.value.category, caught.value.registered) == (stage, category, registered)
    assert flow.result.stage == stage and flow.result.registered is registered
    assert flow.result.session_token == 'session'
    assert ('early_save', 'registered_unactivated', 'uid') in calls if registered else not any(isinstance(c, tuple) for c in calls)
    assert calls[-1] == 'close'
    client.close.assert_called_once()
    factory.assert_called_once()


def test_stage_order_and_early_save_precede_activation(monkeypatch):
    flow, mail, client, calls, factory = stage_harness(monkeypatch)
    flow.run_register(mail)
    assert calls == [
        'open_home', 'restart', 'send_otp', 'confirm_otp', 'register_completion',
        ('early_save', 'registered_unactivated', 'uid'), 'activate_session', 'accept_tos',
        'wake_vm', 'stateful_sharing', 'is_live', 'close',
    ]
    assert flow.result.device_id == 'vm' and flow.result.disclosure_version == 'dynamic'


def test_telemetry_shares_native_session_and_waterfall(monkeypatch):
    flow, mail, client, calls, factory = stage_harness(monkeypatch)
    funnel = Mock()
    caa_factory = Mock(return_value=funnel)
    falco_send = Mock()
    monkeypatch.setattr('backend.registration.flow._caa.Caa', caa_factory)
    monkeypatch.setattr('backend.registration.flow._falco.send', falco_send)
    flow.send_caa = flow.send_falco = True
    flow.run_register(mail)
    assert caa_factory.call_args.kwargs['waterfall_id'] == client.waterfall_id
    assert all(call.args[0] is client.s for call in funnel.mock_calls)
    assert [call[0] for call in funnel.mock_calls] == [
        'page_shown', 'focus', 'continue_clicked', 'registration_start', 'otp_typed',
        'otp_success', 'birthday_start', 'birthday_next', 'create_success', 'login_success',
    ]
    first, second = falco_send.call_args_list
    assert first.args[0] is second.args[0] is client.s
    assert first.args[3] == second.args[3]
