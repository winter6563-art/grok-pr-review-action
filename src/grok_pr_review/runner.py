"""Decide whether to call Grok, then print or post the review."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import TextIO

from grok_pr_review.config import Mode, PullRequest, Settings, load_event, pull_request_from
from grok_pr_review.errors import (
    EXIT_OK,
    MISSING_KEY_MESSAGE,
    MISSING_PULL_REQUEST_MESSAGE,
    MISSING_TOKEN_MESSAGE,
    ConfigError,
    MissingKeyError,
    ReviewError,
)
from grok_pr_review.github_api import GitHubClient, Transport, urllib_transport
from grok_pr_review.grok import ReviewModel, XaiSdkReviewer
from grok_pr_review.prompt import prepare_diff, render_comment, system_prompt, user_prompt
from grok_pr_review.redact import public_detail, redact
from grok_pr_review.resources import package_text

ClientFactory = Callable[[str], ReviewModel]


def run(
    settings: Settings,
    *,
    client_factory: ClientFactory | None = None,
    transport: Transport | None = None,
    out: TextIO,
    summary_path: str | None = None,
) -> int:
    http = transport or urllib_transport

    if settings.mode is Mode.FIXTURE:
        _emit(out, summary_path, _fixture_text())
        return EXIT_OK

    event = load_event(settings.event_path)
    pr = pull_request_from(settings, event)

    if pr.closed:
        _emit(out, summary_path, "Pull request is closed. No request was sent.\n")
        return EXIT_OK

    if settings.skip_drafts and pr.draft:
        label = f"#{pr.number}" if pr.number is not None else "the draft pull request"
        _emit(
            out,
            summary_path,
            f"Skipping draft pull request {label}. "
            "It will be reviewed when marked ready for review. No request was sent.\n",
        )
        return EXIT_OK

    api_key = settings.api_key.strip()
    github_token = settings.github_token.strip()
    if not api_key:
        raise MissingKeyError(MISSING_KEY_MESSAGE)

    if settings.diff_file:
        diff = _read_diff_file(settings.diff_file)
    else:
        _require_token(github_token)
        repository, number = _require_target(pr)
        diff = GitHubClient(github_token, settings.api_url, http).fetch_diff(repository, number)

    if not diff.strip():
        _emit(out, summary_path, "The pull request diff is empty. No Grok request was sent.\n")
        return EXIT_OK

    if settings.mode is Mode.REVIEW:
        # Check before the model call so a missing token does not spend an API request.
        _require_token(github_token)
        _require_target(pr)

    safe_diff, truncated = prepare_diff(
        redact(diff, api_key, github_token, settings.api_key, settings.github_token),
        settings.max_diff_chars,
    )
    factory = client_factory or (
        lambda key: XaiSdkReviewer(key, timeout=settings.timeout_seconds)
    )
    reviewer = factory(api_key)
    try:
        answer = reviewer.review(
            model=settings.model,
            system_prompt=system_prompt(settings.language),
            user_prompt=user_prompt(pr, safe_diff, truncated=truncated),
        )
    except ReviewError:
        raise
    except Exception as exc:
        raise ReviewError(
            "Grok API request failed: "
            + public_detail(exc, api_key, github_token, settings.api_key, settings.github_token)
        ) from None

    answer = redact(answer, api_key, github_token, settings.api_key, settings.github_token).strip()
    if not answer:
        raise ReviewError("Grok returned an empty review. Nothing was posted.")

    comment = render_comment(model=settings.model, body=answer, pr=pr)
    if settings.mode is Mode.DRY_RUN:
        _emit(
            out,
            summary_path,
            "Dry run. The review below was not posted and does not approve or merge.\n\n" + comment,
        )
        return EXIT_OK

    repository, number = _require_target(pr)
    GitHubClient(github_token, settings.api_url, http).post_comment_review(
        repository,
        number,
        comment,
        pr.head_sha or None,
    )
    _emit(
        out,
        summary_path,
        f"Posted an advisory review comment on {repository}#{number}. "
        "This action does not approve or merge.\n\n" + comment,
    )
    return EXIT_OK


def _require_token(github_token: str) -> None:
    if not github_token:
        raise ConfigError(MISSING_TOKEN_MESSAGE)


def _require_target(pr: PullRequest) -> tuple[str, int]:
    if not pr.repository or pr.number is None:
        raise ConfigError(MISSING_PULL_REQUEST_MESSAGE)
    return pr.repository, pr.number


def _read_diff_file(path: str) -> str:
    expanded = os.path.expanduser(path)
    if not os.path.isfile(expanded):
        raise ConfigError(f"Diff file not found: {expanded}. No request was sent.")
    with open(expanded, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _fixture_text() -> str:
    example = package_text("example-review.md").strip()
    return (
        "Fixture mode. This is the checked-in example review, not a live Grok response, "
        "and it was not posted.\n\n" + example + "\n"
    )


def _emit(out: TextIO, summary_path: str | None, text: str) -> None:
    if not text.endswith("\n"):
        text += "\n"
    out.write(text)
    if not summary_path:
        return
    try:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write(text)
    except OSError:
        return
