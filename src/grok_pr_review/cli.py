"""Command line entry for the action and for a local fixture run."""

from __future__ import annotations

import os
import sys

from grok_pr_review.config import load_settings
from grok_pr_review.errors import EXIT_FAILURE, ReviewError
from grok_pr_review.redact import redact
from grok_pr_review.runner import run


def main(argv: list[str] | None = None) -> int:
    secrets = [
        os.environ.get("XAI_API_KEY", ""),
        os.environ.get("GROK_PR_API_KEY_INPUT", ""),
        os.environ.get("GITHUB_TOKEN", ""),
        os.environ.get("GROK_PR_GITHUB_TOKEN", ""),
        os.environ.get("GH_TOKEN", ""),
    ]
    try:
        settings = load_settings(argv)
        secrets.extend([settings.api_key, settings.github_token])
        return run(
            settings,
            out=sys.stdout,
            summary_path=os.environ.get("GITHUB_STEP_SUMMARY"),
        )
    except ReviewError as exc:
        print(redact(str(exc), *secrets), file=sys.stderr)
        return exc.exit_code
    except Exception as exc:
        print(redact(f"Unexpected error: {exc}", *secrets), file=sys.stderr)
        return EXIT_FAILURE


def cli_entry() -> None:
    raise SystemExit(main())
