<!-- source: checked-in-example -->

This record shows the comment shape. It is not a live response from Grok. The diff it refers to is `sample.diff` in this directory: a new webhook helper and one test.

## Risks

`notify.py` sends the webhook by passing a shell string to `subprocess.run(..., shell=True)`. The payload and the bearer token are interpolated into that string. A payload that contains a single quote can break out of the `--data` argument and run other commands. The token is also visible to anything that can read the process list on the host running the helper.

`curl` is invoked without a timeout. A stalled endpoint holds the caller until something outside the helper kills the process.

## Suggestions

- Invoke `curl` with an argument list and `shell=False`, or use the standard-library HTTP client, so the token and the payload are not parsed by a shell.
- Pass the token as a header argument, not inside a string a shell expands.
- Set a timeout of a few seconds, and surface a non-success status to the caller.
- Add a test whose payload contains a quote and a shell metacharacter, and assert the helper does not start a shell.

## What looks sound

The helper rejects a URL whose scheme is not `https` before it does any network work. `test_rejects_http` covers that rejection with `http://example.test/hook`, so a clear-text webhook fails closed in the unit test.
