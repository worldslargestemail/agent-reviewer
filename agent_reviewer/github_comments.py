"""Import GitHub PR comments into a review round."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class GitHubCommentError(RuntimeError):
    """Raised when GitHub comments cannot be imported."""


@dataclass(frozen=True)
class GitHubComment:
    source: str
    author: str
    created_at: str
    body: str
    url: str | None = None
    path: str | None = None
    line: int | None = None


def run_gh_json(args: list[str]) -> Any:
    proc = subprocess.run(
        ["gh", *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise GitHubCommentError(f"gh {' '.join(args)} failed: {detail}")
    if not proc.stdout.strip():
        return []
    return json.loads(proc.stdout)


def fetch_pr_comments(repo: str, pr_number: int) -> list[GitHubComment]:
    issue_comments = run_gh_json(
        ["api", f"repos/{repo}/issues/{pr_number}/comments"]
    )
    review_comments = run_gh_json(
        ["api", f"repos/{repo}/pulls/{pr_number}/comments"]
    )

    comments: list[GitHubComment] = []
    for item in issue_comments:
        comments.append(
            GitHubComment(
                source="conversation",
                author=item.get("user", {}).get("login", "unknown"),
                created_at=item.get("created_at", ""),
                body=item.get("body", ""),
                url=item.get("html_url"),
            )
        )
    for item in review_comments:
        comments.append(
            GitHubComment(
                source="inline",
                author=item.get("user", {}).get("login", "unknown"),
                created_at=item.get("created_at", ""),
                body=item.get("body", ""),
                url=item.get("html_url"),
                path=item.get("path"),
                line=item.get("line") or item.get("original_line"),
            )
        )
    return sorted(comments, key=lambda item: item.created_at)


def write_github_comments(path: Path, *, repo: str, pr_number: int) -> Path:
    comments = fetch_pr_comments(repo, pr_number)
    path.write_text(render_comments(repo=repo, pr_number=pr_number, comments=comments), encoding="utf-8")
    return path


def render_comments(*, repo: str, pr_number: int, comments: list[GitHubComment]) -> str:
    lines = [f"# GitHub Comments: {repo} PR #{pr_number}", ""]
    if not comments:
        lines.extend(["No GitHub comments found.", ""])
        return "\n".join(lines)

    for index, comment in enumerate(comments, start=1):
        location = ""
        if comment.path:
            location = f" `{comment.path}`"
            if comment.line:
                location += f":{comment.line}"
        lines.extend(
            [
                f"## {index}. {comment.source} by @{comment.author}{location}",
                "",
                f"Created: `{comment.created_at}`",
            ]
        )
        if comment.url:
            lines.append(f"URL: {comment.url}")
        lines.extend(["", comment.body.strip() or "(empty comment)", ""])
    return "\n".join(lines).rstrip() + "\n"
