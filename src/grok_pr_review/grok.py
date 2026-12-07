"""Live reviews go through the official xAI SDK.

The call matches the current chat guide: ``Client(api_key=..., timeout=...)``,
``chat.create(model=..., store_messages=False)``, append the system and user
messages, then ``sample()``. ``store_messages`` is false so this client does
not ask xAI to store the pull request text.

Nothing in this module runs at import time. A missing key is rejected before
``XaiSdkReviewer`` is constructed.
"""

from __future__ import annotations

from typing import Protocol

from grok_pr_review.errors import ReviewError
from grok_pr_review.redact import public_detail


class ReviewModel(Protocol):
    def review(self, *, model: str, system_prompt: str, user_prompt: str) -> str:
        """Return the review markdown."""


class XaiSdkReviewer:
    def __init__(self, api_key: str, timeout: float) -> None:
        self._api_key = api_key
        self._timeout = timeout

    def review(self, *, model: str, system_prompt: str, user_prompt: str) -> str:
        try:
            from xai_sdk import Client
            from xai_sdk.chat import system, user
        except ImportError:
            raise ReviewError(
                "Could not import the official xai-sdk package. "
                "Install grok-pr-review-action with its dependencies. Nothing was posted."
            ) from None
        try:
            client = Client(api_key=self._api_key, timeout=self._timeout)
            chat = client.chat.create(model=model, store_messages=False)
            chat.append(system(system_prompt))
            chat.append(user(user_prompt))
            content = chat.sample().content
        except ReviewError:
            raise
        except Exception as exc:
            raise ReviewError(
                "Grok API request failed: " + public_detail(exc, self._api_key)
            ) from None
        text = (content or "").strip()
        if not text:
            raise ReviewError("Grok returned an empty review. Nothing was posted.")
        return text
