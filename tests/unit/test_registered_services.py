"""注册结果路由仍按原顺序测活、归还邀请码及回流自有码。"""
from unittest.mock import Mock, call

import pytest

from backend.webui.routes import registered
from backend.webui.schemas import CheckLiveReq, RedeemAccountReq


def test_live_check_preserves_missing_error_and_persistence_rules(monkeypatch):
    db = Mock()
    db.get_registered.side_effect = [None, {'email': 'empty'}, {'email': 'broken'}, {'email': 'live'}]
    db.import_invite_codes.return_value = {'inserted': 1}
    check = Mock(side_effect=[{'status': 'no_session', 'label': '无会话'}, RuntimeError('offline'),
                              {'status': 'live', 'label': '活号', 'own_code': 'OWN'}])
    monkeypatch.setattr(registered, 'db', db)
    monkeypatch.setattr(registered, 'check_account_live', check)
    result = registered.api_check_live(CheckLiveReq(emails=['missing', 'empty', 'broken', 'live'],
                                                   proxy=' proxy ', auto_pool_own_code=True))
    assert [info['status'] for info in result['results'].values()] == ['not_found', 'no_session', 'error', 'live']
    assert result['pooled_new'] == 1
    db.update_live_check.assert_called_once()
    assert db.update_live_check.call_args.args[0] == 'live'
    db.import_invite_codes.assert_called_once_with(['OWN'], max_uses=30, source='check:live')
    assert all(c.kwargs['proxy'] == 'proxy' for c in check.call_args_list)


@pytest.mark.parametrize('mode', ['pool', 'single'])
def test_redemption_counts_and_returns_each_pool_claim_once(monkeypatch, mode):
    db = Mock()
    db.get_registered.side_effect = [{'email': 'A'}, {'email': 'B'}, {'email': 'C'}, None]
    db.claim_invite_code.side_effect = ['ONE', 'TWO', 'THREE']
    redeem = Mock(side_effect=[RuntimeError('offline'), {'ok': False, 'reason': 'invalid'},
                               {'ok': True, 'reason': 'redeemed', 'own_code': 'OWN', 'session_token': 'session'}])
    monkeypatch.setattr(registered, 'db', db)
    monkeypatch.setattr(registered, 'redeem_registered_account', redeem)
    result = registered.api_redeem_registered(RedeemAccountReq(
        emails=['A', 'B', 'C', 'missing'], redeem_mode=mode, invite_code=' FIXED ', proxy=' proxy ',
    ))
    assert (result['redeemed'], result['failed'], result['harvested_codes']) == (1, 3, ['OWN'])
    if mode == 'pool':
        assert db.finish_invite_code.call_args_list == [
            call('ONE', False, 'network_error'), call('TWO', False, 'invalid'), call('THREE', True, 'redeemed'),
        ]
    else:
        db.claim_invite_code.assert_not_called()
        db.finish_invite_code.assert_not_called()
        assert all(c.args[1] == 'FIXED' for c in redeem.call_args_list)
    db.mark_done.assert_called_once_with('C')
    db.import_invite_codes.assert_called_once_with(['OWN'], max_uses=30, source='redeem:C')
