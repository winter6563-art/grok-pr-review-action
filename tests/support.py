"""Shared fakes. These tests never call xAI or GitHub."""

from __future__ import annotations

import json
from io import StringIO

from grok_pr_review.config import Mode, Settings

API_KEY = "xai-test-key-1234567890"
GITHUB_TOKEN = "test-github-token-1234567890"


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "mode": Mode.REVIEW,
        "api_key": API_KEY,
        "github_token": GITHUB_TOKEN,
        "model": "grok-4.7",
        "language": "English",
        "max_diff_chars": 80_000,
        "timeout_seconds": 300,
        "skip_drafts": True,
        "repository": "acme/app",
        "pull_number": 12,
        "diff_file": "",
        "event_path": "",
        "api_url": "https://api.github.com",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


class FakeModel:
    def __init__(self, text: str = "", error: BaseException | None = None) -> None:
        self.text = text or (
            "## Risks\nA shell command is built from the payload.\n\n"
            "## Suggestions\nPass curl an argument list.\n\n"
            "## What looks sound\nThe https check rejects clear-text URLs.\n"
        )
        self.error = error
        self.calls: list[dict[str, str]] = []

    def review(self, *, model: str, system_prompt: str, user_prompt: str) -> str:
        self.calls.append(
            {"model": model, "system_prompt": system_prompt, "user_prompt": user_prompt}
        )
        if self.error:
            raise self.error
        return self.text


class FakeTransport:
    def __init__(
        self,
        diff: bytes = b"diff --git a/notify.py b/notify.py\n+shell=True\n",
        get_status: int = 200,
        post_status: int = 200,
        error: BaseException | None = None,
    ) -> None:
        self.diff = diff
        self.get_status = get_status
        self.post_status = post_status
        self.error = error
        self.calls: list[dict[str, object]] = []

    def __call__(
        self,
        method: str,
        url: str,
        headers: object,
        body: bytes | None,
    ) -> tuple[int, bytes]:
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        if self.error:
            raise self.error
        if method == "GET":
            return self.get_status, self.diff
        return self.post_status, b'{"id": 1}'


def posted_payload(transport: FakeTransport) -> dict[str, str]:
    posts = [call for call in transport.calls if call["method"] == "POST"]
    assert len(posts) == 1
    body = posts[0]["body"]
    assert isinstance(body, bytes)
    payload = json.loads(body.decode("utf-8"))
    assert isinstance(payload, dict)
    return payload


def run_capture(settings: Settings, **kwargs: object) -> tuple[int, str]:
    from grok_pr_review.runner import run

    out = StringIO()
    code = run(settings, out=out, **kwargs)  # type: ignore[arg-type]
    return code, out.getvalue()
