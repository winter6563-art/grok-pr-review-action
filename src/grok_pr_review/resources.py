"""Read files shipped inside the package."""

from __future__ import annotations

import importlib.resources


def package_text(name: str) -> str:
    return (
        importlib.resources.files("grok_pr_review")
        .joinpath("data")
        .joinpath(name)
        .read_text(encoding="utf-8")
    )
