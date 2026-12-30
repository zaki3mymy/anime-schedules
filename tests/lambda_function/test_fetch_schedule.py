import json
from datetime import UTC, datetime
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

from anime_schedules import lambda_function


@pytest.fixture(autouse=True)
def _env(monkeypatch, stub_api):
    monkeypatch.setenv("ANNICT_TOKEN", "annict-token")
    monkeypatch.setenv("ANNICT_ENDPOINT", stub_api.url)


def test_requests_programs_from_18_to_26_jst(stub_api):
    stub_api.body = json.dumps({"programs": []}).encode()

    lambda_function._fetch_schedule(datetime(2025, 7, 10, 18, 1, 2, 345678, tzinfo=UTC))

    [request] = stub_api.requests
    url = urlsplit(request.path)
    assert request.method == "GET"
    assert url.path == "/v1/me/programs"
    # 日本時間の 7/10 18:00 〜 7/11 02:00 を UTC で表したもの
    assert parse_qs(url.query) == {
        "filter_started_at_gt": ["2025-07-10T09:00:00+00:00"],
        "filter_started_at_lt": ["2025-07-10T17:00:00+00:00"],
        "sort_started_at": ["asc"],
    }
    assert request.headers["authorization"] == "Bearer annict-token"
    # urllib の既定の User-Agent では、Annict が 403 を返す
    assert request.headers["user-agent"].startswith("curl/")


def test_uses_annict_when_endpoint_is_not_set(monkeypatch):
    monkeypatch.delenv("ANNICT_ENDPOINT")

    with (
        patch.object(lambda_function, "urlopen", side_effect=RuntimeError) as urlopen,
        pytest.raises(RuntimeError),
    ):
        lambda_function._fetch_schedule(datetime(2025, 7, 10, tzinfo=UTC))

    url = urlopen.call_args.args[0].full_url
    assert url.startswith("https://api.annict.com/v1/me/programs?")


@pytest.mark.parametrize(
    ("response", "count"),
    [
        ({"programs": [{"id": 1}, {"id": 2}]}, 2),
        ({"programs": []}, 0),
        ({}, 0),
    ],
)
def test_returns_response_and_records_count(stub_api, response, count):
    stub_api.body = json.dumps(response).encode()
    span = Mock()

    with (
        patch.object(lambda_function.trace, "get_current_span", return_value=span),
        patch.object(lambda_function, "_fetched_count_histogram") as histogram,
    ):
        actual = lambda_function._fetch_schedule(datetime(2025, 7, 10, tzinfo=UTC))

    assert actual == response
    span.set_attribute.assert_called_once_with("annict.programs_count", count)
    histogram.record.assert_called_once_with(count)


def test_raises_when_annict_returns_error(stub_api):
    stub_api.status = 403

    with pytest.raises(HTTPError, match="403"):
        lambda_function._fetch_schedule(datetime(2025, 7, 10, tzinfo=UTC))
