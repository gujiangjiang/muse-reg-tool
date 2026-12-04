import json
from pathlib import Path

import pytest


def test_provider_metadata_and_relay_parsers_match_characterization():
    from backend.mail.providers import list_providers
    from backend.mail.providers.icloud_relay import parse_relay_html

    expected = json.loads((Path(__file__).parents[1] / 'contracts/mail.json').read_text())
    assert list_providers() == expected['providers']
    for case in expected['relay']:
        assert parse_relay_html(case['input']) == case['output']


@pytest.mark.parametrize('body,expected', [
    ('Your code is 123456', '123456'), ('color: #123456', None),
    ('確認コード 654321', '654321'), ('no code here', None),
])
def test_outlook_text_extraction_is_preserved(body, expected):
    from backend.mail.providers.outlook import _extract_otp_from_html
    assert _extract_otp_from_html(body) == expected
