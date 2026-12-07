"""Read a pull request diff and post one advisory review comment.

The review event is always COMMENT. This module has no approve and no merge call.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Mapping
from typing import Protocol
from urllib.parse import quote

from grok_pr_review.errors import MISSING_TOKEN_MESSAGE, ConfigError, ReviewError
from grok_pr_review.redact import public_detail, redact

REVIEW_EVENT = "COMMENT"
_GITHUB_TIMEOUT_SECONDS = 30


class Transport(Protocol):
    def __call__(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        """Return the HTTP status and response body."""


class GitHubClient:
    def __init__(self, token: str, api_url: str, transport: Transport) -> None:
        self._token = token.strip()
        self._api_url = api_url.rstrip("/")
        self._transport = transport

    def fetch_diff(self, repository: str, number: int) -> str:
        self._require_token()
        url = f"{self._api_url}/repos/{_repository_path(repository)}/pulls/{number}"
        status, raw = self._call("GET", url, self._headers("application/vnd.github.diff"), None)
        text = raw.decode("utf-8", errors="replace")
        if status != 200:
            detail = redact(_short(text), self._token)
            raise ReviewError(f"GitHub could not return the diff ({status}). {detail}")
        return text

    def post_comment_review(
        self,
        repository: str,
        number: int,
        body: str,
        commit_id: str | None,
    ) -> None:
        """Post a summary review. The event is COMMENT, which does not approve."""
        self._require_token()
        if not body.strip():
            raise ReviewError("Review body is empty. Nothing was posted.")
        payload: dict[str, str] = {"body": body, "event": REVIEW_EVENT}
        if commit_id:
            payload["commit_id"] = commit_id
        url = f"{self._api_url}/repos/{_repository_path(repository)}/pulls/{number}/reviews"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = dict(self._headers("application/vnd.github+json"))
        headers["Content-Type"] = "application/json"
        status, raw = self._call("POST", url, headers, data)
        if status not in (200, 201):
            detail = redact(_short(raw.decode("utf-8", errors="replace")), self._token)
            raise ReviewError(f"GitHub could not post the review ({status}). {detail}")

    def _require_token(self) -> None:
        if not self._token:
            raise ConfigError(MISSING_TOKEN_MESSAGE)

    def _headers(self, accept: str) -> dict[str, str]:
        return {
            "Accept": accept,
            "Authorization": f"Bearer {self._token}",
            "User-Agent": "grok-pr-review-action",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _call(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        try:
            return self._transport(method, url, headers, body)
        except ReviewError:
            raise
        except Exception as exc:
            raise ReviewError(
                "GitHub request failed: " + public_detail(exc, self._token)
            ) from None


def urllib_transport(
    method: str,
    url: str,
    headers: Mapping[str, str],
    body: bytes | None,
) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
    try:
        with urllib.request.urlopen(request, timeout=_GITHUB_TIMEOUT_SECONDS) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _repository_path(repository: str) -> str:
    owner, repo = repository.split("/", 1)
    return f"{quote(owner, safe='')}/{quote(repo, safe='')}"


def _short(text: str, limit: int = 300) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[:limit] + "..."
