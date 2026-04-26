# Agent Reviewer

A local, human-in-the-loop reviewer coordinator.

The tool lives outside the repositories it reviews. By default it writes review
runs under this repo's ignored `runs/` directory, so target repositories stay
clean.

## Install For Local Use

From `D:\agent-reviewer`:

```bash
python -m pip install -e .
```

That gives you the `agent-reviewer` command. You can also run the module form
from this source tree:

```bash
python -m agent_reviewer.dispatch --help
```

## Start Round 1

```bash
agent-reviewer start --repo D:\algorithms --base main --head HEAD
```

If `--base` is omitted, the tool uses `main` when present, then `master`.

This creates a run like:

```text
runs/algorithms/<run-id>/
  diff.patch
  manifest.json
  rounds/
    001/
      human.md
      prompts/
        correctness.md
        tests.md
        performance.md
        maintainability.md
        security.md
      responses/
        correctness.json
        tests.json
        performance.json
        maintainability.json
        security.json
```

## GitHub Comment Import

Importing PR comments currently uses the GitHub CLI (`gh`). Install and authenticate it before running `agent-reviewer import-github-comments`. Publishing review comments uses the GitHub REST API directly with `GITHUB_TOKEN` or `GH_TOKEN`.

## Where You Leave Comments

Leave your notes in the active round's `human.md` file:

```text
runs/<repo-name>/<run-id>/rounds/001/human.md
```

Those comments are the human-tool input for the next review round. Keep them as
plain Markdown: questions, decisions, severity calibration, things agents missed,
or instructions for the next pass.

## Merge Agent Responses

After reviewer JSON files are filled in:

```bash
agent-reviewer aggregate runs/algorithms/<run-id> --round 1
```

The merged review is written to:

```text
runs/algorithms/<run-id>/rounds/001/review.md
```

## Publish Back To GitHub

Set a token with permission to comment on the PR:

```bash
set GITHUB_TOKEN=ghp_...
```

Then publish the round review to the PR conversation:

```bash
agent-reviewer publish-github-review runs/algorithms/<run-id> --round 1
```

The publisher adds an invisible round marker and updates the same comment when
rerun, so repeated publishes refine the round instead of spamming the PR.
Use `--new-comment` only when you intentionally want another PR comment.

Dogfood note: this repository is safe to review with the tool itself.

## Start Another Round

```bash
agent-reviewer new-round runs/algorithms/<run-id>
```

The next round prompt points agents at the previous round's `review.md` and the
previous `human.md`, so each pass can respond to what happened before.

## Optional Local Branches

For patch-producing reviewers, create one local branch per reviewer in the
reviewed repo:

```bash
agent-reviewer start --repo D:\algorithms --base main --head HEAD --branch-mode local
```

Branches use this shape:

```text
agent-review/<run-id>/<reviewer-name>
```

The dispatcher only creates the branches. It does not check them out, merge
them, or push them.

## Select Reviewers

```bash
agent-reviewer start --repo D:\algorithms --agent correctness --agent tests
```

Available reviewers:

- `correctness`
- `tests`
- `performance`
- `maintainability`
- `security`



