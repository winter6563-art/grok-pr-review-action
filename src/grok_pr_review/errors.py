"""Failures a caller can show without a traceback."""

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_CONFIG = 2

MISSING_KEY_MESSAGE = (
    "XAI_API_KEY is missing or blank. "
    "Pass the xai-api-key input from the repository secret XAI_API_KEY, "
    "or set the XAI_API_KEY environment variable. "
    "No request was sent. "
    "Use mode fixture to print the checked-in example review without a key."
)

MISSING_TOKEN_MESSAGE = (
    "GITHUB_TOKEN is missing or blank. "
    "Pass the github-token input or set GITHUB_TOKEN. "
    "No request was sent."
)

MISSING_PULL_REQUEST_MESSAGE = (
    "No pull request to review. "
    "Run this action on a pull_request event, or set repository and pull-request-number. "
    "No request was sent."
)


class ReviewError(Exception):
    """An expected failure. exit_code is what the process returns."""

    exit_code = EXIT_FAILURE


class ConfigError(ReviewError):
    """The run was rejected before calling Grok."""

    exit_code = EXIT_CONFIG


class MissingKeyError(ConfigError):
    """The xAI key is missing or blank. No client is constructed."""
