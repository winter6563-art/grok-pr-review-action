"""Remove configured secrets from text that might be printed."""


def redact(text: str, *secrets: str) -> str:
    """Replace each non-blank secret with ``[REDACTED]``.

    Matching is exact. A secret shorter than one non-space character is ignored
    so an empty environment variable cannot wipe the message.
    """
    if not text:
        return ""
    redacted = text
    seen: set[str] = set()
    for secret in secrets:
        if not secret or not secret.strip():
            continue
        for candidate in (secret.strip(), secret):
            if not candidate.strip() or candidate in seen:
                continue
            seen.add(candidate)
            redacted = redacted.replace(candidate, "[REDACTED]")
    return redacted


def public_detail(exc: BaseException, *secrets: str, limit: int = 500) -> str:
    """One line, secrets removed, safe to print when a request fails."""
    detail = redact(str(exc), *secrets).replace("\r", " ").replace("\n", " ").strip()
    if len(detail) > limit:
        return detail[:limit] + "..."
    return detail
