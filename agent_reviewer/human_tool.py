"""Human-tool prompt generation."""

from __future__ import annotations

from pathlib import Path

from .agents import ReviewerSpec


def write_human_prompts(
    *,
    prompts_dir: Path,
    responses_dir: Path,
    diff_path: Path,
    human_comments_path: Path,
    github_comments_path: Path,
    reviewers: list[ReviewerSpec],
    manifest: dict[str, object],
    round_number: int,
    previous_review_path: Path | None = None,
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
                human_comments_path=human_comments_path,
                github_comments_path=github_comments_path,
                manifest=manifest,
                round_number=round_number,
                previous_review_path=previous_review_path,
            ),
            encoding="utf-8",
        )
        response_path.write_text(render_response_template(reviewer), encoding="utf-8")


def write_human_comment_template(path: Path, *, round_number: int) -> None:
    path.write_text(
        f"""# Human Comments / Round {round_number:03d}

Use this file only when comments are not coming from GitHub UI.

Preferred flow:

1. Leave comments in the GitHub PR conversation or inline review UI.
2. Run `agent-reviewer import-github-comments ...` to cache them as `github_comments.md`.
3. Add anything here that should stay local to this run.

## Notes

- 
""",
        encoding="utf-8",
    )


def render_prompt(
    *,
    reviewer: ReviewerSpec,
    diff_path: Path,
    response_path: Path,
    human_comments_path: Path,
    github_comments_path: Path,
    manifest: dict[str, object],
    round_number: int,
    previous_review_path: Path | None,
) -> str:
    changed_files = manifest.get("changed_files", [])
    branches = manifest.get("branches") if isinstance(manifest.get("branches"), dict) else {}
    branch = branches.get(reviewer.name) if branches else None
    questions = "\n".join(f"- {question}" for question in reviewer.questions)
    files = "\n".join(f"- `{path}`" for path in changed_files) or "- No changed files detected."

    branch_line = ""
    if branch:
        branch_line = f"\nOptional local branch for this reviewer: `{branch}`\n"

    previous_line = ""
    if previous_review_path:
        previous_line = f"Previous round review: `{previous_review_path}`\n"

    github_line = ""
    if manifest.get("github"):
        github_line = f"GitHub comments cache: `{github_comments_path}`\n"

    return f"""# {reviewer.display_name} / Round {round_number:03d}

You are acting as the `{reviewer.name}` reviewer for review run `{manifest["run_id"]}`.

Focus:
{reviewer.focus}
{branch_line}
Base: `{manifest["base"]}`
Head: `{manifest["head"]}`
Diff file: `{diff_path}`
Human comments: `{human_comments_path}`
{github_line}{previous_line}Response file: `{response_path}`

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
