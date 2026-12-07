import sys
import types

import pytest

from grok_pr_review.errors import ReviewError
from grok_pr_review.grok import XaiSdkReviewer
from tests.support import API_KEY


def _install_fake_sdk(monkeypatch: pytest.MonkeyPatch, sample_result: object) -> dict[str, object]:
    seen: dict[str, object] = {}

    class FakeChat:
        def append(self, message: object) -> None:
            seen.setdefault("messages", []).append(message)  # type: ignore[union-attr]

        def sample(self) -> object:
            seen["sampled"] = True
            if isinstance(sample_result, Exception):
                raise sample_result
            return sample_result

    class FakeChatAPI:
        def create(self, **kwargs: object) -> FakeChat:
            seen["create"] = kwargs
            return FakeChat()

    class FakeClient:
        def __init__(self, api_key: str, timeout: float) -> None:
            seen["api_key"] = api_key
            seen["timeout"] = timeout
            self.chat = FakeChatAPI()

    sdk = types.ModuleType("xai_sdk")
    sdk.Client = FakeClient  # type: ignore[attr-defined]
    chat = types.ModuleType("xai_sdk.chat")

    def system(text: str) -> tuple[str, str]:
        return ("system", text)

    def user(text: str) -> tuple[str, str]:
        return ("user", text)

    chat.system = system  # type: ignore[attr-defined]
    chat.user = user  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "xai_sdk", sdk)
    monkeypatch.setitem(sys.modules, "xai_sdk.chat", chat)
    return seen


def test_sdk_reviewer_uses_the_official_chat_call(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        content = "## Risks\nNone.\n"

    seen = _install_fake_sdk(monkeypatch, Response())
    text = XaiSdkReviewer(API_KEY, timeout=300).review(
        model="grok-4.7",
        system_prompt="be careful",
        user_prompt="diff",
    )
    assert text.startswith("## Risks")
    assert seen["api_key"] == API_KEY
    assert seen["timeout"] == 300
    assert seen["create"] == {"model": "grok-4.7", "store_messages": False}
    assert seen["messages"] == [("system", "be careful"), ("user", "diff")]
    assert seen["sampled"] is True


def test_sdk_error_does_not_leak_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _install_fake_sdk(monkeypatch, RuntimeError(f"permission denied {API_KEY}"))
    with pytest.raises(ReviewError, match="Grok API request failed") as caught:
        XaiSdkReviewer(API_KEY, timeout=30).review(
            model="grok-4.7",
            system_prompt="sys",
            user_prompt="user",
        )
    assert API_KEY not in str(caught.value)
    assert caught.value.__cause__ is None
    assert seen["sampled"] is True


def test_empty_sdk_content_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        content = "  \n"

    _install_fake_sdk(monkeypatch, Response())
    with pytest.raises(ReviewError, match="empty review"):
        XaiSdkReviewer(API_KEY, timeout=30).review(
            model="grok-4.7",
            system_prompt="sys",
            user_prompt="user",
        )


def test_missing_sdk_is_reported_without_a_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "xai_sdk", None)
    monkeypatch.setitem(sys.modules, "xai_sdk.chat", None)
    with pytest.raises(ReviewError, match="xai-sdk"):
        XaiSdkReviewer(API_KEY, timeout=30).review(
            model="grok-4.7",
            system_prompt="sys",
            user_prompt="user",
        )


def test_installed_sdk_imports() -> None:
    import xai_sdk
    from xai_sdk import Client
    from xai_sdk.chat import system, user

    assert xai_sdk is not None
    assert Client.__name__ == "Client"
    assert callable(system)
    assert callable(user)
