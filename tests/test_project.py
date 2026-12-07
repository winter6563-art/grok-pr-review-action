import os
import subprocess
import sys
from pathlib import Path

from grok_pr_review.config import DEFAULT_MODEL
from grok_pr_review.resources import package_text

ROOT = Path(__file__).resolve().parents[1]


def _text(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_readme_is_bilingual_and_shows_how_to_install() -> None:
    readme = _text("README.md")
    assert "中文说明" in readme
    for event in ("opened", "synchronize", "reopened", "ready_for_review"):
        assert event in readme
    assert "winter6563-art/grok-pr-review-action@<commit-sha>" in readme
    assert "XAI_API_KEY" in readme
    assert "--mode fixture" in readme
    assert "Offline fixture demo" in readme
    assert "examples/fixture-demo.txt" in readme
    assert "离线 fixture 演示" in readme
    assert "xai-api-key" in readme
    assert "building-with-grok" in readme
    assert "does not approve" in readme
    assert "不会批准" in readme
    assert "MIT" in readme


def test_fixture_demo_file_is_the_keyless_command_output() -> None:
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
    assert result.stderr == ""
    assert result.stdout == _text("examples/fixture-demo.txt")


def test_example_review_matches_the_sample_diff() -> None:
    review = package_text("example-review.md")
    diff = package_text("sample.diff")
    assert "not a live response" in review
    assert "## Risks" in review
    assert "## Suggestions" in review
    assert "## What looks sound" in review
    assert "shell=True" in diff
    assert "shell=True" in review
    assert "test_rejects_http" in diff
    assert "test_rejects_http" in review


def test_action_metadata() -> None:
    action = _text("action.yml")
    assert "using: composite" in action
    assert 'default: grok-4.7' in action or f"default: {DEFAULT_MODEL}" in action
    assert DEFAULT_MODEL == "grok-4.7"
    assert "run: python -m grok_pr_review" in action
    assert "--api-key" not in action
    run_lines = [line.strip() for line in action.splitlines() if line.strip().startswith("run:")]
    assert all("xai-api-key" not in line and "XAI_API_KEY" not in line for line in run_lines)
    description = next(line for line in action.splitlines() if line.startswith("description:"))
    assert len(description.split(":", 1)[1].strip()) <= 125


def test_workflows_cover_events_and_offline_python() -> None:
    example = _text("examples/workflow.yml")
    ci = _text(".github/workflows/ci.yml")
    fixture = _text(".github/workflows/fixture.yml")
    for event in ("opened", "synchronize", "reopened", "ready_for_review"):
        assert event in example
        assert event in fixture
    assert "winter6563-art/grok-pr-review-action@<commit-sha>" in example
    assert "pull-requests: write" in example
    assert "secrets.XAI_API_KEY" in example
    assert "pull_request_target" not in example
    assert "APPROVE" not in example
    for version in ("3.11", "3.12", "3.13"):
        assert version in ci
    assert "pytest" in ci
    assert 'mode: fixture' in fixture
    assert "xai-api-key" not in fixture


def test_license_env_example_and_gitignore() -> None:
    license_text = _text("LICENSE")
    assert "MIT License" in license_text
    assert "winter6563-art" in license_text
    example = _text(".env.example")
    assert any(line.strip() == "XAI_API_KEY=" for line in example.splitlines())
    ignored = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=ROOT, check=False)
    visible = subprocess.run(["git", "check-ignore", "-q", ".env.example"], cwd=ROOT, check=False)
    assert ignored.returncode == 0
    assert visible.returncode == 1
