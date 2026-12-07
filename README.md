![Grok PR Review](docs/banner.png)

# Grok PR Review

A GitHub Action other repositories can install. On a pull request it reads the diff, asks Grok through the official [xAI Python SDK](https://docs.x.ai), and posts one comment. The comment covers risks, concrete suggestions, and what looks sound. It does not approve the pull request, and it does not merge it. Findings do not fail the check.

This is a different tool from [building-with-grok](https://github.com/winter6563-art/building-with-grok). That project is a local multi-agent workbench: configurable roles share a workspace on your machine. This one is a single review step that runs inside GitHub Actions.

## Offline fixture demo

No API key is required. Fixture mode is the local demo.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m grok_pr_review --mode fixture
python -m pytest
```

`python -m grok_pr_review --mode fixture` prints the checked-in example and exits 0. It does not call xAI and it does not post anything. The command output is saved in [`examples/fixture-demo.txt`](examples/fixture-demo.txt). The review body is [`src/grok_pr_review/data/example-review.md`](src/grok_pr_review/data/example-review.md). The diff it discusses is [`src/grok_pr_review/data/sample.diff`](src/grok_pr_review/data/sample.diff). That pair is an illustrative record, not a live response.

Fixture mode is for this demo. A review of a pull request still needs a key, from the `xai-api-key` input or from `XAI_API_KEY`. A missing or blank key exits 2, before any GitHub or xAI request.

GitHub Actions runs the same pytest suite on Python 3.11, 3.12, and 3.13, then runs the fixture command with an empty key. The workflow [`.github/workflows/fixture.yml`](.github/workflows/fixture.yml) runs this action in fixture mode on pull requests, so the Action wiring is exercised without a secret.

## Add it to another repository

Pin a commit or a release tag. Create an Actions secret named `XAI_API_KEY`. Copy [`examples/workflow.yml`](examples/workflow.yml):

```yaml
name: Grok PR review

on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]

permissions:
  contents: read
  pull-requests: write

concurrency:
  group: grok-pr-review-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true

jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - name: Review with Grok
        uses: winter6563-art/grok-pr-review-action@<commit-sha>
        with:
          xai-api-key: ${{ secrets.XAI_API_KEY }}
```

The workflow does not check out the pull request. The action reads the diff from the GitHub API and posts a review with event `COMMENT`. A later step in the same job sees Python 3.12, because the action selects that interpreter.

Replace `<commit-sha>` with the commit you trust, or with a tag once one is published. `@main` moves.

Draft pull requests are skipped. Marking one ready runs the `ready_for_review` event, and that run does review. Each later push posts a new comment. This version does not edit the previous one.

A pull request from a fork does not receive Actions secrets, so the run stops with the missing-key error below and sends no request. The example workflow uses `pull_request`, not `pull_request_target`.

## Modes

| `mode` | Key | What it does |
| --- | --- | --- |
| `review` (default) | required | Calls Grok and posts one advisory comment. |
| `dry-run` | required | Calls Grok, prints the review, posts nothing. |
| `fixture` | not used | Prints the checked-in example. No API call. |

```yaml
with:
  xai-api-key: ${{ secrets.XAI_API_KEY }}
  mode: dry-run
  model: grok-4.7
  language: English
```

`language` is the language of the review body. The banner above it stays in English and says the comment does not approve or merge. `model` is passed through to the SDK. The default is `grok-4.7`, the model in the current xAI chat guide. `timeout-seconds` defaults to 300. Reasoning models can take longer; the chat guide uses a much higher client timeout, and you can raise this input up to 3600. `max-diff-chars` defaults to 80000. A longer diff is truncated and the prompt says so.

A local dry run, which does call the API:

```bash
export XAI_API_KEY="your-key"
python -m grok_pr_review --mode dry-run --diff-file src/grok_pr_review/data/sample.diff
```

The process reads `XAI_API_KEY` from the environment. There is no key flag, and the action does not load a `.env` file. [`.env.example`](.env.example) only names the variable. `.env` is gitignored.

You can also set the repository secret and pass nothing but the input shown above. If the input is blank, the action uses the `XAI_API_KEY` environment variable.

## Errors

A missing or blank key exits 2, before any GitHub or xAI request:

```text
XAI_API_KEY is missing or blank. Pass the xai-api-key input from the repository secret XAI_API_KEY, or set the XAI_API_KEY environment variable. No request was sent. Use mode fixture to print the checked-in example review without a key.
```

An xAI or GitHub failure exits 1. The message says the request failed, and the key and the token are removed from it. The process does not print a traceback. A review that reports risks still exits 0. Only a broken run fails the job. Require the check only if you want a failed API call to block merging; the comment itself never approves, requests changes, or merges.

## What is sent

The pull request title, description, and diff are sent to `api.x.ai` through `xai_sdk.Client`. The chat is created with `store_messages=False`, so this client does not ask xAI to store the conversation. Do not run the action on a diff that contains secrets. If the configured key or GitHub token appears in the diff or in the answer, the action removes it before the prompt is sent and before the comment is posted.

The action installs `xai-sdk` from PyPI on the runner. A live review also needs outbound HTTPS to `api.x.ai`.

## Develop

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

The suite covers the missing-key stop, redaction, the COMMENT review payload, draft and closed skips, fixture mode, and the SDK call shape. The SDK is imported. It is not called. `tests/` replaces the client and the HTTP transport.

```text
action.yml                 composite action
src/grok_pr_review/        review runner and xAI SDK call
src/grok_pr_review/data/   sample diff and example review
examples/fixture-demo.txt  output of the offline fixture command
examples/workflow.yml      workflow for other repositories
.github/workflows/ci.yml   pytest on Python 3.11, 3.12, and 3.13
```

## License

MIT. See [LICENSE](LICENSE).

## 中文说明

这是一个给其他仓库安装的 GitHub Action。拉取请求打开、更新、重新打开或标记为可审阅时，它读取 diff，用 xAI 官方 Python SDK 调用 Grok，然后发一条评论。评论包含风险、具体修改建议，以及看起来没问题的部分。它不会批准这个拉取请求，也不会合并。评论里指出了风险，检查也不会因此失败。

[building-with-grok](https://github.com/winter6563-art/building-with-grok) 是在本机跑的多智能体工作台。这个仓库是另一类工具：装进 GitHub Actions 的单步审阅。

**离线 fixture 演示**

不需要密钥。`fixture` 是本机演示。

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m grok_pr_review --mode fixture
python -m pytest
```

`python -m grok_pr_review --mode fixture` 打印仓库里的示例评论，退出码是 0，不会请求 xAI，也不会发评论。命令输出保存在 `examples/fixture-demo.txt`。评论正文在 `src/grok_pr_review/data/example-review.md`，对应的 diff 在 `src/grok_pr_review/data/sample.diff`。这是放进仓库的说明记录，不是现场接口返回。

`fixture` 用来做这个演示。真正审阅拉取请求仍然需要密钥，从输入 `xai-api-key` 或环境变量 `XAI_API_KEY` 传入。密钥缺失或只有空白时，退出码是 2，并且在任何 GitHub 或 xAI 请求之前就停下来。

CI 在 Python 3.11、3.12、3.13 上跑测试，并用空密钥再跑一次 `fixture`。`.github/workflows/fixture.yml` 会在本仓库的拉取请求上以 `fixture` 模式运行这个 Action。

**装到别的仓库**

把 `examples/workflow.yml` 复制到目标仓库。把 `<commit-sha>` 换成你信任的提交或以后发布的 tag。在 Actions secrets 里添加 `XAI_API_KEY`。不要把密钥写进 workflow 文件。

```yaml
name: Grok PR review

on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]

permissions:
  contents: read
  pull-requests: write

jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - name: Review with Grok
        uses: winter6563-art/grok-pr-review-action@<commit-sha>
        with:
          xai-api-key: ${{ secrets.XAI_API_KEY }}
```

这条 workflow 不会检出拉取请求的代码。Action 用 GitHub API 读 diff，并以 `COMMENT` 事件发表审阅。`COMMENT` 不是批准。

草稿会跳过。标记为可审阅时，`ready_for_review` 会触发一次真正的审阅。之后每次推送都会再发一条新评论，这一版不会回去改旧评论。

来自 fork 的拉取请求拿不到 Actions secret，会以缺少密钥退出，并且不会发请求。示例用的是 `pull_request`，不是 `pull_request_target`。

**三种模式**

| 模式 | 密钥 | 行为 |
| --- | --- | --- |
| `review`（默认） | 需要 | 调用 Grok，发一条建议性评论 |
| `dry-run` | 需要 | 调用 Grok，只打印，不发评论 |
| `fixture` | 不使用 | 打印仓库里的示例，不调用接口 |

`language` 决定评论正文的语言，英文横幅仍会说明这条评论不会批准、也不会合并。默认模型是 `grok-4.7`。`timeout-seconds` 默认 300，最长可设 3600。`max-diff-chars` 默认 80000，超出的部分会截断，并在提示里说明。

本机试运行会真正调用接口：

```bash
export XAI_API_KEY="你的密钥"
python -m grok_pr_review --mode dry-run --diff-file src/grok_pr_review/data/sample.diff
```

密钥只从环境变量 `XAI_API_KEY` 读取，或者从 Action 输入 `xai-api-key` 传入。没有密钥参数，也不会自动加载 `.env`。`.env.example` 只写了变量名。`.env` 已被忽略。

**错误**

密钥缺失或只有空白时，退出码是 2，并且在任何 GitHub 或 xAI 请求之前就停下来。提示里会写 `XAI_API_KEY is missing or blank` 和 `No request was sent`。

接口失败时退出码是 1。提示会说明请求失败，并从文字里去掉密钥和 GitHub token，不打印 traceback。评论里写了风险时退出码仍是 0。只有运行本身坏了，任务才会失败。

**会发送什么**

拉取请求的标题、说明和 diff 会通过 `xai_sdk.Client` 发到 `api.x.ai`。创建对话时 `store_messages=False`，这个客户端不会要求 xAI 保存这段对话。不要对含有密钥的 diff 运行它。如果配置的密钥或 token 出现在 diff 或回答里，发送前和发评论前都会被去掉。

运行器需要能访问 PyPI 来安装 `xai-sdk`。现场审阅还需要能访问 `api.x.ai`。

**测试**

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

测试覆盖缺密钥即停止、脱敏、评论事件必须是 `COMMENT`、跳过草稿和已关闭的请求，以及 SDK 的调用形状。测试会导入 SDK，但不会向它发请求。

**许可证**

MIT。见 [LICENSE](LICENSE)。
