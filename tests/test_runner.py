import json
from pathlib import Path

import pytest

from grok_pr_review.config import Mode, load_settings
from grok_pr_review.errors import MISSING_KEY_MESSAGE, ConfigError, MissingKeyError, ReviewError
from grok_pr_review.resources import package_text
from tests.support import API_KEY, GITHUB_TOKEN, FakeModel, FakeTransport, make_settings, posted_payload, run_capture


def test_missing_or_blank_key_sends_no_request() -> None:
    transport = FakeTransport()

    def factory(api_key: str) -> FakeModel:
        raise AssertionError(f"client constructed for {api_key}")

    for key in ("", "   "):
        settings = make_settings(api_key=key, diff_file="unused.diff")
        with pytest.raises(MissingKeyError, match="No request was sent"):
            run_capture(settings, client_factory=factory, transport=transport)
    assert transport.calls == []
    assert "XAI_API_KEY" in MISSING_KEY_MESSAGE


def test_fixture_mode_needs_no_key_and_prints_the_example() -> None:
    transport = FakeTransport()

    def factory(api_key: str) -> FakeModel:
        raise AssertionError(api_key)

    code, output = run_capture(
        make_settings(
            mode=Mode.FIXTURE,
            api_key="",
            github_token="",
            event_path="/no/such/github-event.json",
        ),
        client_factory=factory,
        transport=transport,
    )
    assert code == 0
    assert "not a live Grok response" in output
    assert "## Risks" in output
    assert "## Suggestions" in output
    assert "## What looks sound" in output
    assert transport.calls == []


def test_draft_and_closed_pull_requests_skip_before_any_request(tmp_path: Path) -> None:
    transport = FakeTransport()

    def factory(api_key: str) -> FakeModel:
        raise AssertionError(api_key)

    draft = tmp_path / "draft.json"
    draft.write_text(
        json.dumps({"action": "opened", "pull_request": {"number": 4, "draft": True}}),
        encoding="utf-8",
    )
    code, output = run_capture(
        make_settings(api_key="", event_path=str(draft), pull_number=None),
        client_factory=factory,
        transport=transport,
    )
    assert code == 0
    assert "Skipping draft pull request #4" in output

    closed = tmp_path / "closed.json"
    closed.write_text(
        json.dumps({"action": "closed", "pull_request": {"number": 4, "draft": False}}),
        encoding="utf-8",
    )
    code, output = run_capture(
        make_settings(api_key=API_KEY, event_path=str(closed)),
        client_factory=factory,
        transport=transport,
    )
    assert code == 0
    assert "closed" in output
    assert transport.calls == []


def test_review_posts_a_comment_and_does_not_approve_or_merge(tmp_path: Path) -> None:
    diff = tmp_path / "change.diff"
    diff.write_text(package_text("sample.diff"), encoding="utf-8")
    model = FakeModel()
    transport = FakeTransport()
    summary = tmp_path / "summary.md"
    code, output = run_capture(
        make_settings(diff_file=str(diff)),
        client_factory=lambda _key: model,
        transport=transport,
        summary_path=str(summary),
    )
    assert code == 0
    payload = posted_payload(transport)
    assert payload["event"] == "COMMENT"
    assert set(payload) == {"body", "event"}
    assert "does not approve" in payload["body"]
    assert "does not merge" in payload["body"]
    assert "## Risks" in payload["body"]
    assert "APPROVE" not in payload["event"]
    assert all("/merge" not in str(call["url"]) for call in transport.calls)
    assert transport.calls[0]["method"] == "POST"
    assert "Posted an advisory review comment on acme/app#12" in output
    assert summary.read_text(encoding="utf-8") == output
    assert API_KEY not in output
    assert GITHUB_TOKEN not in output


def test_findings_do_not_fail_the_run(tmp_path: Path) -> None:
    diff = tmp_path / "change.diff"
    diff.write_text("+token = secret\n", encoding="utf-8")
    model = FakeModel(
        "## Risks\nThis can leak a token.\n\n## Suggestions\nRemove it.\n\n## What looks sound\nThe test exists.\n"
    )
    code, _output = run_capture(
        make_settings(diff_file=str(diff)),
        client_factory=lambda _key: model,
        transport=FakeTransport(),
    )
    assert code == 0


def test_dry_run_does_not_post(tmp_path: Path) -> None:
    diff = tmp_path / "change.diff"
    diff.write_text("+print('ok')\n", encoding="utf-8")
    transport = FakeTransport()
    code, output = run_capture(
        make_settings(mode=Mode.DRY_RUN, diff_file=str(diff), github_token="", repository="", pull_number=None),
        client_factory=lambda _key: FakeModel(),
        transport=transport,
    )
    assert code == 0
    assert "Dry run" in output
    assert "## Suggestions" in output
    assert transport.calls == []


def test_api_failure_redacts_the_key_and_posts_nothing(tmp_path: Path) -> None:
    diff = tmp_path / "change.diff"
    diff.write_text("+print('ok')\n", encoding="utf-8")
    transport = FakeTransport()
    model = FakeModel(error=RuntimeError(f"unavailable {API_KEY}"))
    with pytest.raises(ReviewError, match="Grok API request failed") as caught:
        run_capture(
            make_settings(diff_file=str(diff)),
            client_factory=lambda _key: model,
            transport=transport,
        )
    assert API_KEY not in str(caught.value)
    assert caught.value.__cause__ is None
    assert transport.calls == []


def test_key_in_the_diff_or_the_answer_is_not_forwarded(tmp_path: Path) -> None:
    diff = tmp_path / "change.diff"
    diff.write_text(f"+token = '{API_KEY}'\n+also {GITHUB_TOKEN}\n", encoding="utf-8")
    model = FakeModel(f"## Risks\nThe diff contains {API_KEY}.\n")
    transport = FakeTransport()
    run_capture(
        make_settings(diff_file=str(diff)),
        client_factory=lambda _key: model,
        transport=transport,
    )
    assert model.calls
    assert API_KEY not in model.calls[0]["user_prompt"]
    assert GITHUB_TOKEN not in model.calls[0]["user_prompt"]
    assert "[REDACTED]" in model.calls[0]["user_prompt"]
    payload = posted_payload(transport)
    assert API_KEY not in payload["body"]
    assert "[REDACTED]" in payload["body"]


def test_empty_diff_does_not_call_the_model(tmp_path: Path) -> None:
    diff = tmp_path / "empty.diff"
    diff.write_text("   \n", encoding="utf-8")

    def factory(api_key: str) -> FakeModel:
        raise AssertionError(api_key)

    code, output = run_capture(
        make_settings(diff_file=str(diff)),
        client_factory=factory,
        transport=FakeTransport(),
    )
    assert code == 0
    assert "No Grok request was sent" in output


def test_missing_token_is_rejected_before_the_model_call(tmp_path: Path) -> None:
    diff = tmp_path / "change.diff"
    diff.write_text("+print('ok')\n", encoding="utf-8")

    def factory(api_key: str) -> FakeModel:
        raise AssertionError(api_key)

    with pytest.raises(ConfigError, match="GITHUB_TOKEN"):
        run_capture(
            make_settings(diff_file=str(diff), github_token=""),
            client_factory=factory,
            transport=FakeTransport(),
        )


def test_github_diff_is_fetched_then_posted_on_that_commit(tmp_path: Path) -> None:
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps(
            {
                "action": "synchronize",
                "pull_request": {
                    "number": 12,
                    "title": "Count",
                    "draft": False,
                    "head": {"sha": "abcdef1", "ref": "feature"},
                    "base": {"ref": "main", "repo": {"full_name": "acme/app"}},
                },
            }
        ),
        encoding="utf-8",
    )
    model = FakeModel()
    transport = FakeTransport(diff=b"diff --git a/a.py b/a.py\n+value = 1\n")
    code, _output = run_capture(
        make_settings(event_path=str(event), repository="", pull_number=None),
        client_factory=lambda _key: model,
        transport=transport,
    )
    assert code == 0
    assert [call["method"] for call in transport.calls] == ["GET", "POST"]
    assert "value = 1" in model.calls[0]["user_prompt"]
    payload = posted_payload(transport)
    assert payload["event"] == "COMMENT"
    assert payload["commit_id"] == "abcdef1"


def test_prompt_uses_the_requested_language(tmp_path: Path) -> None:
    diff = tmp_path / "change.diff"
    diff.write_text("+pass\n", encoding="utf-8")
    model = FakeModel()
    run_capture(
        make_settings(diff_file=str(diff), language="Chinese"),
        client_factory=lambda _key: model,
        transport=FakeTransport(),
    )
    assert "Chinese" in model.calls[0]["system_prompt"]


def test_load_settings_round_trip_for_a_local_dry_run(tmp_path: Path) -> None:
    diff = tmp_path / "change.diff"
    diff.write_text("+pass\n", encoding="utf-8")
    settings = load_settings(
        ["--mode", "dry-run", "--diff-file", str(diff), "--model", "grok-4.7"],
        {"XAI_API_KEY": API_KEY},
    )
    code, output = run_capture(settings, client_factory=lambda _key: FakeModel(), transport=FakeTransport())
    assert code == 0
    assert "Dry run" in output
