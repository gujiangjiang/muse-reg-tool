"""协议协作模块仍通过同一客户端会话发出原请求。"""
import json
from types import SimpleNamespace
from unittest.mock import Mock

from backend.protocol.musepy.client import MuseClient


def offline_client():
    client = MuseClient.__new__(MuseClient)
    client.fp, client.lang, client.raw_lang = 'chrome142', 'ja', 'ja'
    client.csrf, client.waterfall_id = 'csrf', 'waterfall'
    client.requires_name, client.tos_content_version = True, None
    client.s = Mock()
    return client


def test_native_auth_keeps_headers_body_and_updates_original_state():
    client = offline_client()
    client.s.post.return_value = SimpleNamespace(status_code=200, json=lambda: {
        'requires_name': False, 'tos': {'content_version': 'dynamic-tos'},
        'auth_meta_session': {'frl_account_id': 'account'},
    })
    client.send_otp('offline@example.test')
    request = client.s.post.call_args
    assert request.args == ('https://muse.ai/api/auth/native/send-otp',)
    assert request.kwargs['data'] == '{"contact_point":"offline@example.test","region":"JP"}'
    assert request.kwargs['headers']['X-Hatch-CSRF-Token'] == 'csrf'
    assert request.kwargs['headers']['X-Hatch-Waterfall-Id'] == 'waterfall'
    client.confirm_otp('012345')
    assert client.requires_name is False and client.tos_content_version == 'dynamic-tos'
    client.register_completion('1990-01-01', '名', '姓')
    assert json.loads(client.s.post.call_args.kwargs['data']) == {
        'date_of_birth': '1990-01-01', 'tos_content_version': 'dynamic-tos', 'remember_device': True,
    }
    assert client.account_id == 'account'


def test_hatch_wake_uses_same_session_and_preserves_uuid_injection(monkeypatch):
    client = offline_client()
    vm_id = '12345678-1234-1234-1234-123456789abc'
    client.s.get.return_value.text = f'{{"vmId":"{vm_id}"}}'
    monkeypatch.setattr('backend.protocol.musepy.client._uuid', Mock(side_effect=['connect', 'open']))
    assert client.wake_vm() == vm_id
    request = client.s.post.call_args
    assert request.args == ('https://muse.ai/api/hatch/vm/wake',)
    assert json.loads(request.kwargs['data']) == {
        'vm_id': vm_id, 'retry_count': 0, 'connect_attempt_id': 'connect',
        'wake_trigger': 'mount', 'open_id': 'open', 'away_ms': 0,
    }
    client.stateful_sharing()
    assert client.s.post.call_args.kwargs['data'] == ''
    client.s.get.return_value.text = 'no vm'
    client.s.post.reset_mock()
    assert client.wake_vm() is None
    client.s.post.assert_not_called()
