import json

import pytest

from grok_pr_review.errors import ConfigError, ReviewError
from grok_pr_review.github_api import REVIEW_EVENT, GitHubClient
from tests.support import GITHUB_TOKEN, FakeTransport


def test_review_event_constant_is_comment_only() -> None:
    assert REVIEW_EVENT == "COMMENT"


def test_fetch_and_post_use_the_diff_and_review_endpoints() -> None:
    transport = FakeTransport()
    client = GitHubClient(GITHUB_TOKEN, "https://api.github.com", transport)
    diff = client.fetch_diff("acme/app", 12)
    assert "shell=True" in diff
    client.post_comment_review("acme/app", 12, "hello 风险", "abc123def456")

    get, post = transport.calls
    assert get["method"] == "GET"
    assert str(get["url"]).endswith("/repos/acme/app/pulls/12")
    assert "application/vnd.github.diff" in str(get["headers"])
    assert post["method"] == "POST"
    assert str(post["url"]).endswith("/repos/acme/app/pulls/12/reviews")
    assert "/merge" not in str(post["url"])
    payload = json.loads(post["body"])  # type: ignore[arg-type]
    assert payload == {
        "body": "hello 风险",
        "event": "COMMENT",
        "commit_id": "abc123def456",
    }
    assert "风险".encode() in post["body"]  # type: ignore[operator]


def test_missing_token_does_not_call_github() -> None:
    transport = FakeTransport()
    client = GitHubClient("  ", "https://api.github.com", transport)
    with pytest.raises(ConfigError, match="GITHUB_TOKEN"):
        client.fetch_diff("acme/app", 12)
    assert transport.calls == []


def test_github_error_body_cannot_carry_the_token() -> None:
    transport = FakeTransport(
        get_status=500,
        diff=f"upstream said {GITHUB_TOKEN}".encode(),
    )
    client = GitHubClient(GITHUB_TOKEN, "https://api.github.com", transport)
    with pytest.raises(ReviewError, match="could not return the diff") as caught:
        client.fetch_diff("acme/app", 12)
    assert GITHUB_TOKEN not in str(caught.value)
    assert caught.value.__cause__ is None


def test_transport_exception_is_redacted() -> None:
    transport = FakeTransport(error=RuntimeError(f"dial failed {GITHUB_TOKEN}"))
    client = GitHubClient(GITHUB_TOKEN, "https://api.github.com", transport)
    with pytest.raises(ReviewError, match="GitHub request failed") as caught:
        client.post_comment_review("acme/app", 12, "body", None)
    assert GITHUB_TOKEN not in str(caught.value)
    assert caught.value.__cause__ is None
