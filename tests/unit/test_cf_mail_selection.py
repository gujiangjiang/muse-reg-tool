import time
from unittest.mock import Mock

from backend.mail.providers.cf_temp import CFTempEmailProvider


def test_late_arriving_old_message_cannot_supply_current_code(monkeypatch):
    provider = CFTempEmailProvider("https://mail.example.test", domain="example.test", session=Mock())
    old = {"id": "old", "created_at": "2000-01-01 00:00:00", "raw": "code 111111"}
    fresh = {"id": "new", "raw": "code 222222"}
    monkeypatch.setattr(provider, "_get_mails", Mock(side_effect=[[], [old], [fresh]]))
    monkeypatch.setattr("backend.mail.providers.cf_temp.time.sleep", lambda _: None)
    assert provider.wait_for_otp("user@example.test", issued_after=time.time()) == "222222"
