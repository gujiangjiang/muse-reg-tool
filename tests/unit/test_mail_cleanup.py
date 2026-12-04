import io
import json
from unittest.mock import Mock

from backend.mail.contracts import close_provider
from backend.mail.providers.cf_temp import CFTempEmailProvider


def test_provider_closes_only_sessions_it_created(monkeypatch):
    owned = Mock()
    monkeypatch.setattr('curl_cffi.requests.Session', lambda **kwargs: owned)
    provider = CFTempEmailProvider('https://mail.example.test', domain='example.test')
    close_provider(provider)
    close_provider(provider)
    assert owned.close.call_count == 1
    injected = Mock()
    close_provider(CFTempEmailProvider('https://mail.example.test', domain='example.test', session=injected))
    injected.close.assert_not_called()


def test_oauth_and_graph_response_handles_are_closed(monkeypatch):
    from backend.mail.outlook import oauth, graph

    response = io.BytesIO(json.dumps({'access_token': 'offline-token'}).encode())
    monkeypatch.setattr(oauth.urllib.request, 'urlopen', lambda *args, **kwargs: response)
    assert oauth.get_outlook_access_token('refresh', 'client')['access_token'] == 'offline-token'
    assert response.closed
    response = io.BytesIO(b'{"value": []}')
    assert graph._graph_list_messages('offline-token', 'inbox') == []
    assert response.closed
