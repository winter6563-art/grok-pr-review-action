import os
import subprocess
import sys
from pathlib import Path

import pytest

from grok_pr_review.cli import cli_entry, main

ROOT = Path(__file__).resolve().parents[1]


def test_main_blank_key_message(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("XAI_API_KEY", "   ")
    monkeypatch.delenv("GROK_PR_API_KEY_INPUT", raising=False)
    code = main(["--mode", "dry-run"])
    assert code == 2
    error = capsys.readouterr().err
    assert "XAI_API_KEY is missing or blank" in error
    assert "No request was sent" in error
    assert "fixture" in error


def test_main_fixture_prints_the_example(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["--mode", "fixture"])
    assert code == 0
    output = capsys.readouterr().out
    assert "not a live Grok response" in output
    assert "## What looks sound" in output


def test_cli_entry_returns_the_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XAI_API_KEY", " ")
    monkeypatch.delenv("GROK_PR_API_KEY_INPUT", raising=False)
    monkeypatch.setattr(sys, "argv", ["grok-pr-review", "--mode", "review"])
    with pytest.raises(SystemExit) as caught:
        cli_entry()
    assert caught.value.code == 2


def test_main_does_not_echo_a_key_passed_as_a_flag(capsys: pytest.CaptureFixture[str]) -> None:
    secret = "xai-leaked-key-1234567890"
    code = main(["--api-key", secret])
    assert code == 2
    captured = capsys.readouterr()
    assert secret not in captured.err
    assert secret not in captured.out


def test_module_fixture_does_not_need_a_key() -> None:
    env = os.environ.copy()
    for name in (
        "XAI_API_KEY",
        "GROK_PR_API_KEY_INPUT",
        "GITHUB_TOKEN",
        "GROK_PR_GITHUB_TOKEN",
        "GH_TOKEN",
    ):
        env.pop(name, None)
    env["PYTHONPATH"] = str(ROOT / "src")
    result = subprocess.run(
        [sys.executable, "-m", "grok_pr_review", "--mode", "fixture"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "not a live Grok response" in result.stdout
    assert "xai-" not in result.stdout
