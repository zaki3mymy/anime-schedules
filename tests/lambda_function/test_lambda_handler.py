import json
from datetime import UTC, datetime
from unittest.mock import Mock, patch

import pytest
from opentelemetry.logs import NoOpLoggerProvider
from opentelemetry.sdk.logs import LoggerProvider

from anime_schedules import lambda_function


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("ANNICT_TOKEN", "token")
    monkeypatch.setenv("NOTIFY_API_KEY", "key")
    monkeypatch.setenv("NOTIFY_ENDPOINT", "https://example.com")


def test_skip_push_when_no_programs():
    with (
        patch.object(lambda_function, "_fetch_schedule", return_value={"programs": []}),
        patch.object(lambda_function, "_push_message") as push,
    ):
        lambda_function.lambda_handler({}, {})

    push.assert_not_called()


def test_push_when_programs_exist():
    program = {
        "started_at": "2025-07-10T13:30:00.000Z",
        "channel": {"name": "TOKYO MX"},
        "work": {"title": "title"},
        "episode": None,
    }
    with (
        patch.object(
            lambda_function, "_fetch_schedule", return_value={"programs": [program]}
        ),
        patch.object(lambda_function, "_push_message") as push,
    ):
        lambda_function.lambda_handler({}, {})

    push.assert_called_once_with(
        [{"type": "text", "text": "title\n2025/07/10 22:30:00\nTOKYO MX\nN/A N/A"}]
    )


def test_fetches_schedule_of_today_in_jst():
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            # UTC では 7/9、日本時間では 7/10 の 0:30
            now = datetime(2025, 7, 9, 15, 30, tzinfo=UTC)
            return now.astimezone(tz) if tz else now.replace(tzinfo=None)

    with (
        patch.object(lambda_function, "datetime", FixedDatetime),
        patch.object(
            lambda_function, "_fetch_schedule", return_value={"programs": []}
        ) as fetch,
    ):
        lambda_function.lambda_handler({}, {})

    fetch.assert_called_once_with(datetime(2025, 7, 10, 0, 30, tzinfo=UTC))


@pytest.mark.parametrize("name", ["ANNICT_TOKEN", "NOTIFY_API_KEY", "NOTIFY_ENDPOINT"])
def test_fails_before_fetching_when_env_is_missing(monkeypatch, name):
    monkeypatch.delenv(name)

    with (
        patch.object(lambda_function, "_fetch_schedule") as fetch,
        pytest.raises(KeyError, match=f"'{name}' is not set"),
    ):
        lambda_function.lambda_handler({}, {})

    fetch.assert_not_called()


def test_sends_fetched_programs_to_notify_api(monkeypatch, stub_api):
    monkeypatch.setenv("ANNICT_ENDPOINT", stub_api.url)
    monkeypatch.setenv("NOTIFY_ENDPOINT", stub_api.url)
    program = {
        "started_at": "2025-07-10T13:30:00.000Z",
        "channel": {"name": "TOKYO MX"},
        "work": {"title": "title"},
        "episode": {"number_text": "第1話", "title": "サブタイトル"},
    }
    stub_api.body = json.dumps({"programs": [program]}).encode()

    lambda_function.lambda_handler({}, {})

    fetch, push = stub_api.requests
    assert fetch.path.startswith("/v1/me/programs?")
    assert push.path == "/notify"
    assert json.loads(push.body) == {
        "messages": ["title\n2025/07/10 22:30:00\nTOKYO MX\n第1話 サブタイトル"]
    }


def test_flushes_logs_after_handling():
    provider = Mock(spec=LoggerProvider)
    with (
        patch.object(lambda_function, "get_logger_provider", return_value=provider),
        patch.object(lambda_function, "_fetch_schedule", return_value={"programs": []}),
    ):
        lambda_function.lambda_handler({}, {})

    provider.force_flush.assert_called_once_with(
        timeout_millis=lambda_function.LOG_FLUSH_TIMEOUT_MILLIS
    )


def test_flushes_logs_even_when_handling_raises():
    provider = Mock(spec=LoggerProvider)
    with (
        patch.object(lambda_function, "get_logger_provider", return_value=provider),
        patch.object(
            lambda_function, "_fetch_schedule", side_effect=RuntimeError("boom")
        ),
        pytest.raises(RuntimeError),
    ):
        lambda_function.lambda_handler({}, {})

    provider.force_flush.assert_called_once()


def test_skips_flush_without_sdk():
    # SDK が設定されていないときは、API の ProxyLoggerProvider が返る（force_flush が無い）。
    # ProxyLoggerProvider は公開されていないので、同じく force_flush の無い公開の NoOpLoggerProvider で代える
    with (
        patch.object(
            lambda_function, "get_logger_provider", return_value=NoOpLoggerProvider()
        ),
        patch.object(lambda_function, "_fetch_schedule", return_value={"programs": []}),
    ):
        lambda_function.lambda_handler({}, {})
