import pytest
from backend.storage.serialization import registered_record


@pytest.mark.parametrize("raw,expected", [(None, {}), ("", {}), ("invalid", {}), ('{"name":"A"}', {"name": "A"}), ('[]', [])])
def test_full_row_preserves_existing_json_fallback_and_credentials(raw, expected):
    row = {"email": "user@example.test", "session_token": "session", "extra_json": raw}
    assert registered_record(row) == {"email": "user@example.test", "session_token": "session", "extra": expected}
    assert row["extra_json"] == raw
