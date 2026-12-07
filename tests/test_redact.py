from grok_pr_review.redact import public_detail, redact


def test_redact_replaces_every_copy() -> None:
    secret = "xai-test-key-1234567890"
    text = f"before {secret} middle {secret}"
    assert secret not in redact(text, secret)
    assert redact(text, secret).count("[REDACTED]") == 2


def test_redact_ignores_blank_secrets() -> None:
    assert redact("keep this text", "", "   ") == "keep this text"


def test_redact_strips_padding_around_the_secret() -> None:
    secret = "xai-test-key-1234567890"
    padded = f"  {secret}  "
    assert secret not in redact(f"value {padded}", padded)


def test_public_detail_redacts_before_clipping() -> None:
    secret = "xai-test-key-1234567890"
    error = RuntimeError(secret + " " + ("x" * 800))
    detail = public_detail(error, secret, limit=100)
    assert secret not in detail
    assert detail.startswith("[REDACTED]")
    assert detail.endswith("...")
    assert "\n" not in detail
