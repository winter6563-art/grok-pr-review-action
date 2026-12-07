from grok_pr_review.config import PullRequest
from grok_pr_review.prompt import (
    prepare_diff,
    render_comment,
    system_prompt,
    user_prompt,
)

SAMPLE = """\
## Risks
A shell string includes the token.

## Suggestions
Use an argument list.

## What looks sound
The https check fails closed.
"""


def _pr() -> PullRequest:
    return PullRequest(
        repository="acme/app",
        number=12,
        title="Add webhook",
        body="Ship the helper.",
        draft=False,
        closed=False,
        head_sha="abc123def456",
        head_ref="feature",
        base_ref="main",
        url="https://github.com/acme/app/pull/12",
    )


def test_system_prompt_asks_for_the_three_sections_and_forbids_approval() -> None:
    prompt = system_prompt("Chinese")
    assert "## Risks" in prompt
    assert "## Suggestions" in prompt
    assert "## What looks sound" in prompt
    assert "Chinese" in prompt
    assert "do not approve" in prompt.lower()
    assert "do not suggest merging" in prompt.lower()


def test_user_prompt_contains_the_diff_and_marks_truncation() -> None:
    diff = "line\n" * 50
    short, truncated = prepare_diff(diff, 80)
    assert truncated is True
    assert "truncated" in short
    prompt = user_prompt(_pr(), short, truncated=True)
    assert "Add webhook" in prompt
    assert "acme/app" in prompt
    assert "was truncated" in prompt
    assert short.rstrip() in prompt


def test_fence_grows_when_the_diff_contains_backticks() -> None:
    prompt = user_prompt(_pr(), "example ``` still a diff", truncated=False)
    assert "````diff" in prompt
    assert "example ``` still a diff" in prompt


def test_render_comment_is_advisory_and_names_the_commit() -> None:
    comment = render_comment(model="grok-4.7", body=SAMPLE, pr=_pr())
    assert comment.startswith("<!-- grok-pr-review-action -->")
    assert "does not approve" in comment
    assert "does not merge" in comment
    assert "`grok-4.7`" in comment
    assert "`abc123def456`" in comment
    assert "## Risks" in comment
    assert "## What looks sound" in comment
    assert "https://github.com/acme/app/pull/12" in comment


def test_long_comment_is_bounded() -> None:
    comment = render_comment(model="grok-4.7", body="x" * 70_000, pr=_pr())
    assert len(comment) <= 65_000
    assert comment.endswith("[review truncated]\n")
