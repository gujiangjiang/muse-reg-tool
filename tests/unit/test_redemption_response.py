import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.protocol.musepy.client import MuseClient


@pytest.mark.parametrize("text,expected", [
    ('{"success":true}', (True, "redeemed")),
    ('{\n "other": 1, "success": true\n}', (True, "redeemed")),
    ('{"success":false,"reason":"used_up"}', (False, "used_up")),
    ('{"success":"true"}', (False, "http-200")),
    ('[]', (False, "http-200")),
])
def test_redemption_uses_json_boolean_not_serialized_whitespace(text, expected):
    client = MuseClient.__new__(MuseClient)
    client.fp, client.lang = "chrome142", "ja"
    client.s = Mock()
    client.s.post.return_value = SimpleNamespace(status_code=200, text=text, json=lambda: json.loads(text))
    assert client.redeem("OFFLINE-CODE") == expected
