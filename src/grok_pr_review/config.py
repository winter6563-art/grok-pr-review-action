"""Action inputs and the pull request fields the review needs.

The API key is read from the environment. There is no flag for it, so the
key is not placed on the process command line.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from grok_pr_review.errors import ConfigError

DEFAULT_MODEL = "grok-4.7"
DEFAULT_LANGUAGE = "English"
DEFAULT_MAX_DIFF_CHARS = 80_000
DEFAULT_TIMEOUT_SECONDS = 300
DEFAULT_API_URL = "https://api.github.com"
MARKER = "<!-- grok-pr-review-action -->"

_TRUE = {"1", "true", "yes", "y", "on"}
_FALSE = {"0", "false", "no", "n", "off"}
_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_SHA = re.compile(r"^[0-9a-fA-F]{7,40}$")


class Mode(Enum):
    REVIEW = "review"
    DRY_RUN = "dry-run"
    FIXTURE = "fixture"


@dataclass(frozen=True, repr=False)
class Settings:
    mode: Mode
    api_key: str
    github_token: str
    model: str
    language: str
    max_diff_chars: int
    timeout_seconds: int
    skip_drafts: bool
    repository: str
    pull_number: int | None
    diff_file: str
    event_path: str
    api_url: str

    def __repr__(self) -> str:
        return (
            "Settings("
            f"mode={self.mode.value}, model={self.model}, language={self.language}, "
            f"repository={self.repository or '-'}, pull_number={self.pull_number}, "
            f"api_key={'set' if self.api_key else 'missing'}, "
            f"github_token={'set' if self.github_token else 'missing'})"
        )


@dataclass(frozen=True)
class PullRequest:
    repository: str
    number: int | None
    title: str
    body: str
    draft: bool
    closed: bool
    head_sha: str
    head_ref: str
    base_ref: str
    url: str


def load_settings(
    argv: list[str] | None = None,
    environ: Mapping[str, str] | None = None,
) -> Settings:
    env = os.environ if environ is None else environ
    parser = _parser()
    args = parser.parse_args(argv)

    mode = parse_mode(_first(args.mode, env.get("GROK_PR_MODE"), "review"))
    repository = _first(args.repository, env.get("GROK_PR_REPOSITORY"), env.get("GITHUB_REPOSITORY"))
    if repository and not _REPOSITORY.fullmatch(repository):
        raise ConfigError(
            "repository must look like owner/name. "
            f"Got {_clip(repository)!r}."
        )

    api_url = _first(args.api_url, env.get("GITHUB_API_URL"), DEFAULT_API_URL).rstrip("/")
    if not api_url.startswith("https://") and not api_url.startswith("http://"):
        raise ConfigError("GitHub API URL must start with https:// or http://.")

    return Settings(
        mode=mode,
        api_key=_first_secret(env.get("GROK_PR_API_KEY_INPUT"), env.get("XAI_API_KEY")),
        github_token=_first_secret(
            env.get("GROK_PR_GITHUB_TOKEN"),
            env.get("GITHUB_TOKEN"),
            env.get("GH_TOKEN"),
        ),
        model=_required_line(
            _first(args.model, env.get("GROK_PR_MODEL"), DEFAULT_MODEL),
            "model",
        ),
        language=_required_line(
            _first(args.language, env.get("GROK_PR_LANGUAGE"), DEFAULT_LANGUAGE),
            "language",
        ),
        max_diff_chars=parse_int(
            _first(args.max_diff_chars, env.get("GROK_PR_MAX_DIFF_CHARS"), str(DEFAULT_MAX_DIFF_CHARS)),
            "max-diff-chars",
            minimum=200,
            maximum=200_000,
        ),
        timeout_seconds=parse_int(
            _first(args.timeout_seconds, env.get("GROK_PR_TIMEOUT_SECONDS"), str(DEFAULT_TIMEOUT_SECONDS)),
            "timeout-seconds",
            minimum=10,
            maximum=3600,
        ),
        skip_drafts=_skip_drafts(args.skip_drafts, env.get("GROK_PR_SKIP_DRAFTS")),
        repository=repository,
        pull_number=_pull_number(
            args.pull_number if args.pull_number is not None else env.get("GROK_PR_PULL_NUMBER")
        ),
        diff_file=_first(args.diff_file, env.get("GROK_PR_DIFF_FILE")),
        event_path=_first(args.event_file, env.get("GITHUB_EVENT_PATH")),
        api_url=api_url,
    )


def load_event(path: str) -> dict | None:
    if not path:
        return None
    file = Path(path)
    if not file.is_file():
        raise ConfigError(f"GitHub event file not found: {file}")
    try:
        payload = json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"GitHub event file is not valid JSON: {exc}") from None
    if not isinstance(payload, dict):
        raise ConfigError("GitHub event file must contain a JSON object.")
    return payload


def pull_request_from(settings: Settings, event: dict | None) -> PullRequest:
    pr = (event or {}).get("pull_request") if event else None
    if not isinstance(pr, dict):
        pr = {}
    number = settings.pull_number
    if number is None:
        number = _optional_number(pr.get("number"))
        if number is None and event:
            number = _optional_number(event.get("number"))
    head = pr.get("head") if isinstance(pr.get("head"), dict) else {}
    base = pr.get("base") if isinstance(pr.get("base"), dict) else {}
    sha = head.get("sha") if isinstance(head.get("sha"), str) else ""
    if not _SHA.fullmatch(sha):
        sha = ""
    repository = settings.repository or _event_repository(event, base)
    closed = bool(event) and event.get("action") == "closed"
    return PullRequest(
        repository=repository,
        number=number,
        title=_text(pr.get("title")),
        body=_text(pr.get("body")),
        draft=bool(pr.get("draft")),
        closed=closed,
        head_sha=sha,
        head_ref=_text(head.get("ref")),
        base_ref=_text(base.get("ref")),
        url=_text(pr.get("html_url")),
    )


def parse_mode(value: str) -> Mode:
    normalized = value.strip().lower().replace("_", "-")
    try:
        return Mode(normalized)
    except ValueError:
        raise ConfigError(
            f"Unknown mode {_clip(value)!r}. Use review, dry-run, or fixture."
        ) from None


def parse_int(value: str, label: str, *, minimum: int, maximum: int) -> int:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ConfigError(f"{label} must be an integer.") from None
    if number < minimum or number > maximum:
        raise ConfigError(f"{label} must be between {minimum} and {maximum}.")
    return number


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse would echo the raw arguments. A mistaken --api-key would
        # then print the secret, so the message stays generic.
        raise ConfigError(
            "Could not parse the command. "
            "Read the API key from XAI_API_KEY. There is no key flag. "
            "Run grok-pr-review --help for the options."
        )


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="grok-pr-review",
        description=(
            "Advisory pull request review using the official xAI Grok SDK. "
            "Posts a comment in review mode. Does not approve or merge. "
            "Reads XAI_API_KEY from the environment, never from a flag."
        ),
    )
    parser.add_argument(
        "--mode",
        help="review posts a comment, dry-run prints a live review, fixture prints the example",
    )
    parser.add_argument("--model", help=f"Grok model id (default {DEFAULT_MODEL})")
    parser.add_argument("--language", help=f"Language of the review prose (default {DEFAULT_LANGUAGE})")
    parser.add_argument("--max-diff-chars", dest="max_diff_chars")
    parser.add_argument("--timeout-seconds", dest="timeout_seconds")
    parser.add_argument("--repository", help="owner/name")
    parser.add_argument("--pull-number", dest="pull_number", help="Pull request number")
    parser.add_argument("--diff-file", dest="diff_file", help="Review this diff instead of calling GitHub")
    parser.add_argument("--event-file", dest="event_file", help="GitHub event JSON path")
    parser.add_argument("--api-url", dest="api_url", help="GitHub API base URL")
    drafts = parser.add_mutually_exclusive_group()
    drafts.add_argument(
        "--skip-drafts",
        dest="skip_drafts",
        action="store_const",
        const=True,
        help="Do not review draft pull requests (the default)",
    )
    drafts.add_argument(
        "--no-skip-drafts",
        dest="skip_drafts",
        action="store_const",
        const=False,
        help="Review draft pull requests too",
    )
    parser.set_defaults(skip_drafts=None)
    return parser


def _skip_drafts(cli_value: bool | None, env_value: str | None) -> bool:
    if cli_value is not None:
        return cli_value
    if env_value is not None and env_value.strip():
        return _parse_bool(env_value, "skip-drafts")
    return True


def _parse_bool(value: str, label: str) -> bool:
    lowered = value.strip().lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise ConfigError(f"{label} must be true or false.")


def _pull_number(value: str | None) -> int | None:
    if value is None or not str(value).strip():
        return None
    return parse_int(str(value), "pull-request-number", minimum=1, maximum=1_000_000_000)


def _first(*values: str | None) -> str:
    for value in values:
        if value is not None and str(value).strip():
            return _one_line(str(value).strip())
    return ""


def _first_secret(*values: str | None) -> str:
    for value in values:
        if value is not None and value.strip():
            return value.strip()
    return ""


def _required_line(value: str, label: str) -> str:
    if not value.strip():
        raise ConfigError(f"{label} must not be blank.")
    return _one_line(value.strip())


def _one_line(value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ConfigError("Values must be a single line.")
    return value


def _clip(value: str, limit: int = 80) -> str:
    compact = value.replace("\n", " ").replace("\r", " ")
    if len(compact) <= limit:
        return compact
    return compact[:limit] + "..."


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _optional_number(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int) and value > 0:
        return value
    return None


def _event_repository(event: dict | None, base: dict) -> str:
    repo = base.get("repo") if isinstance(base.get("repo"), dict) else {}
    full_name = repo.get("full_name") if isinstance(repo.get("full_name"), str) else ""
    if full_name and _REPOSITORY.fullmatch(full_name):
        return full_name
    if not event:
        return ""
    top = event.get("repository") if isinstance(event.get("repository"), dict) else {}
    name = top.get("full_name") if isinstance(top.get("full_name"), str) else ""
    if name and _REPOSITORY.fullmatch(name):
        return name
    return ""
