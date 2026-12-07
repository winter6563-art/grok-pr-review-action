import json
from pathlib import Path

import pytest

from grok_pr_review.config import (
    DEFAULT_MODEL,
    Mode,
    load_event,
    load_settings,
    pull_request_from,
)
from grok_pr_review.errors import ConfigError


def test_blank_key_input_falls_back_to_environment() -> None:
    settings = load_settings(
        [],
        {
            "GROK_PR_API_KEY_INPUT": "   ",
            "XAI_API_KEY": "  xai-from-env-1234567890  ",
        },
    )
    assert settings.api_key == "xai-from-env-1234567890"
    assert "xai-from-env" not in repr(settings)
    assert "api_key=set" in repr(settings)


def test_action_input_wins_over_environment_key() -> None:
    settings = load_settings(
        [],
        {
            "GROK_PR_API_KEY_INPUT": "xai-from-input-1234567890",
            "XAI_API_KEY": "xai-from-env-1234567890",
        },
    )
    assert settings.api_key == "xai-from-input-1234567890"


def test_missing_key_is_empty_and_repr_does_not_invent_one() -> None:
    settings = load_settings([], {})
    assert settings.api_key == ""
    assert "missing" in repr(settings)
    assert settings.model == DEFAULT_MODEL
    assert settings.mode is Mode.REVIEW
    assert settings.skip_drafts is True


def test_cli_overrides_mode_and_there_is_no_api_key_flag() -> None:
    settings = load_settings(["--mode", "fixture", "--no-skip-drafts"], {"GROK_PR_MODE": "review"})
    assert settings.mode is Mode.FIXTURE
    assert settings.skip_drafts is False


def test_unknown_mode_is_a_config_error() -> None:
    with pytest.raises(ConfigError, match="Unknown mode"):
        load_settings(["--mode", "approve"], {})


def test_a_mistaken_key_flag_is_not_echoed() -> None:
    secret = "xai-leaked-key-1234567890"
    with pytest.raises(ConfigError) as caught:
        load_settings(["--api-key", secret], {})
    assert secret not in str(caught.value)
    assert "XAI_API_KEY" in str(caught.value)


def test_repository_must_be_owner_and_name() -> None:
    with pytest.raises(ConfigError, match="owner/name"):
        load_settings(["--repository", "not a repo"], {})


def test_pull_number_and_skip_drafts_from_the_environment() -> None:
    settings = load_settings(
        [],
        {"GROK_PR_PULL_NUMBER": "42", "GROK_PR_SKIP_DRAFTS": "false"},
    )
    assert settings.pull_number == 42
    assert settings.skip_drafts is False


def test_event_file_supplies_pull_request_fields(tmp_path: Path) -> None:
    event = {
        "action": "opened",
        "pull_request": {
            "number": 7,
            "title": "Add webhook",
            "body": "please look",
            "draft": False,
            "html_url": "https://github.com/acme/app/pull/7",
            "head": {"sha": "a" * 40, "ref": "feature"},
            "base": {"ref": "main", "repo": {"full_name": "acme/app"}},
        },
    }
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event), encoding="utf-8")
    settings = load_settings(["--event-file", str(path)], {})
    pr = pull_request_from(settings, load_event(settings.event_path))
    assert pr.number == 7
    assert pr.repository == "acme/app"
    assert pr.head_sha == "a" * 40
    assert pr.base_ref == "main"
    assert pr.closed is False
    assert pr.draft is False


def test_closed_action_is_marked_closed(tmp_path: Path) -> None:
    path = tmp_path / "event.json"
    path.write_text(
        json.dumps({"action": "closed", "pull_request": {"number": 3, "draft": False}}),
        encoding="utf-8",
    )
    settings = load_settings(["--event-file", str(path), "--repository", "acme/app"], {})
    pr = pull_request_from(settings, load_event(settings.event_path))
    assert pr.closed is True


def test_invalid_event_json(tmp_path: Path) -> None:
    path = tmp_path / "event.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid JSON"):
        load_event(str(path))


def test_help_mentions_the_environment_and_not_a_key_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        load_settings(["--help"], {})
    assert caught.value.code == 0
    help_text = capsys.readouterr().out
    assert "XAI_API_KEY" in help_text
    assert "--api-key" not in help_text
    assert "fixture" in help_text
