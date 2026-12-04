import logging
from unittest.mock import Mock

from backend.mail.logging import mail_logger, redact_mail_log
from backend.mail.providers.cf_temp import CFTempEmailProvider


def test_mail_log_redacts_codes_tokens_and_pickup_urls(caplog):
    secret = 'OTP=654321 token="private-token" https://u:p@relay.example.test/mail/private-key?key=secret'
    result = redact_mail_log(secret)
    for value in ['654321', 'private-token', 'private-key', 'u:p', 'key=secret']:
        assert value not in result
    with caplog.at_level(logging.INFO):
        mail_logger('mail-test').info('subject %s', 'code 654321')
    assert '654321' not in caplog.text


def test_automatic_code_is_returned_but_never_logged(monkeypatch, caplog):
    provider = CFTempEmailProvider('https://mail.example.test', domain='example.test', session=Mock())
    monkeypatch.setattr(provider, '_get_mails', Mock(side_effect=[[], [{'id': 'new', 'raw': 'code 654321'}]]))
    with caplog.at_level(logging.INFO):
        assert provider.wait_for_otp('user@example.test') == '654321'
    assert '654321' not in caplog.text
