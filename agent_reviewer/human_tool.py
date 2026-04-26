"""Human-tool prompt generation.

This is the intentionally humble first backend. Each reviewer prompt is a file
that can be given to a person, pasted into an LLM, or consumed by a future
worker process. The response schema stays the same either way.
"""

from __future__ import annotations

from pathlib import Path

from .agents import ReviewerSpec


def write_human_prompts(
    *,
    prompts_dir: Path,
    responses_dir: Path,
    diff_path: Path,
    reviewers: list[ReviewerSpec],
    manifest: dict[str, object],
) -> None:
    """Write one Markdown prompt and one JSON template per reviewer."""

    for reviewer in reviewers:
        prompt_path = prompts_dir / f"{reviewer.name}.md"
        response_path = responses_dir / f"{reviewer.name}.json"
        prompt_path.write_text(
            render_prompt(
                reviewer=reviewer,
                diff_path=diff_path,
                response_path=response_path,
                manifest=manifest,
            ),
            encoding="utf-8",
        )
        response_path.write_text(render_response_template(reviewer), encoding="utf-8")


def render_prompt(
    *,
    reviewer: ReviewerSpec,
    diff_path: Path,
    response_path: Path,
    manifest: dict[str, object],
) -> str:
    changed_files = manifest.get("changed_files", [])
    branch = manifest.get("branches", {}).get(reviewer.name) if manifest.get("branches") else None
    questions = "\n".join(f"- {question}" for question in reviewer.questions)
    files = "\n".join(f"- `{path}`" for path in changed_files) or "- No changed files detected."

    branch_line = ""
    if branch:
        branch_line = f"\nOptional local branch for this reviewer: `{branch}`\n"

    return f"""# {reviewer.display_name}

You are acting as the `{reviewer.name}` reviewer for review run `{manifest["run_id"]}`.

Focus:
{reviewer.focus}
{branch_line}
Base: `{manifest["base"]}`
Head: `{manifest["head"]}`
Diff file: `{diff_path}`
Response file: `{response_path}`

## Review Questions

{questions}

## Changed Files

{files}

## Response Schema

Write valid JSON to `{response_path}`. Keep findings concrete and actionable.

```json
{{
  "agent": "{reviewer.name}",
  "summary": "Short reviewer summary.",
  "findings": [
    {{
      "title": "Short issue title",
      "severity": "medium",
      "file": "src/example.py",
      "line": 123,
      "body": "Why this matters and how it can fail.",
      "suggestion": "Optional concrete fix.",
      "confidence": 0.8
    }}
  ]
}}
```

Allowed severities: `critical`, `high`, `medium`, `low`, `nit`.
Use an empty findings array when there are no issues for this lens.
"""


def render_response_template(reviewer: ReviewerSpec) -> str:
    return f"""{{ 
  "agent": "{reviewer.name}",
  "summary": "",
  "findings": []
}}
"""

