import json
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import pytest

from anime_schedules import lambda_function

MESSAGES = [{"type": "text", "text": "番組1"}, {"type": "text", "text": "番組2"}]


@pytest.fixture(autouse=True)
def _env(monkeypatch, stub_api):
    monkeypatch.setenv("NOTIFY_API_KEY", "notify-key")
    monkeypatch.setenv("NOTIFY_ENDPOINT", stub_api.url)


@pytest.fixture
def counter():
    with patch.object(lambda_function, "_notification_counter") as counter:
        yield counter


def test_posts_texts_to_notify_api(stub_api, counter):
    span = Mock()
    with patch.object(lambda_function.trace, "get_current_span", return_value=span):
        lambda_function._push_message(MESSAGES)

    [request] = stub_api.requests
    assert request.method == "POST"
    assert request.path == "/notify"
    assert request.headers["content-type"] == "application/json"
    assert request.headers["x-api-key"] == "notify-key"
    assert json.loads(request.body) == {"messages": ["番組1", "番組2"]}
    counter.add.assert_called_once_with(1, {"status": "success"})
    span.set_attribute.assert_called_once_with("notify.message_count", 2)


def test_raises_and_counts_error_when_notify_api_fails(stub_api, counter):
    stub_api.status = 500

    with pytest.raises(HTTPError, match="500"):
        lambda_function._push_message(MESSAGES)

    counter.add.assert_called_once_with(1, {"status": "error"})
