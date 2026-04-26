# Agent Reviewer Prototype

This is a local MVP for dispatching focused reviewer agents and merging their
perspectives into one review.

The first backend treats a human as the tool: it writes one prompt per reviewer
and one JSON response template per reviewer. A person, LLM, or later worker
process can fill those responses. The aggregator then deduplicates findings and
writes a single `review.md`.

## Start A Review

```bash
python -m agent_reviewer.dispatch start --base main --head HEAD
```

This creates:

```text
.agent-reviews/<run-id>/
  diff.patch
  manifest.json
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

Fill any response JSON files using the schema in the prompt.

## Merge Perspectives

```bash
python -m agent_reviewer.dispatch aggregate .agent-reviews/<run-id>
```

The merged review is written to:

```text
.agent-reviews/<run-id>/review.md
```

## Optional Local Branches

For patch-producing reviewers, create one local branch per reviewer:

```bash
python -m agent_reviewer.dispatch start --base main --head HEAD --branch-mode local
```

Branches use this shape:

```text
agent-review/<run-id>/<reviewer-name>
```

The dispatcher only creates the branches. It does not check them out, merge
them, or push them.

## Select Reviewers

```bash
python -m agent_reviewer.dispatch start --agent correctness --agent tests
```

Available reviewers:

- `correctness`
- `tests`
- `performance`
- `maintainability`
- `security`

