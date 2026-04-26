"""Publish review round output back to GitHub."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


API_ROOT = "https://api.github.com"
DEFAULT_API_VERSION = "2022-11-28"
MAX_COMMENT_CHARS = 64000


class GitHubPublishError(RuntimeError):
    """Raised when a GitHub publish operation fails."""


@dataclass(frozen=True)
class PublishedComment:
    action: str
    comment_id: int
    html_url: str | None


def publish_round_review(
    *,
    repo: str,
    pr_number: int,
    run_id: str,
    round_number: int,
    review_path: Path,
    token_env: str = "GITHUB_TOKEN",
    update_existing: bool = True,
) -> PublishedComment:
    """Create or update a PR conversation comment for a review round."""

    token = get_token(token_env)
    marker = round_marker(run_id=run_id, round_number=round_number)
    body = build_comment_body(
        marker=marker,
        repo=repo,
        pr_number=pr_number,
        run_id=run_id,
        round_number=round_number,
        review_path=review_path,
    )

    owner, repo_name = split_repo(repo)
    existing_id: int | None = None
    if update_existing:
        for comment in list_issue_comments(owner, repo_name, pr_number, token):
            if marker in str(comment.get("body") or ""):
                existing_id = int(comment["id"])
                break

    if existing_id is not None:
        response = github_api(
            "PATCH",
            f"/repos/{owner}/{repo_name}/issues/comments/{existing_id}",
            token=token,
            payload={"body": body},
        )
        return PublishedComment(
            action="updated",
            comment_id=int(response["id"]),
            html_url=response.get("html_url"),
        )

    response = github_api(
        "POST",
        f"/repos/{owner}/{repo_name}/issues/{pr_number}/comments",
        token=token,
        payload={"body": body},
    )
    return PublishedComment(
        action="created",
        comment_id=int(response["id"]),
        html_url=response.get("html_url"),
    )


def build_comment_body(
    *,
    marker: str,
    repo: str,
    pr_number: int,
    run_id: str,
    round_number: int,
    review_path: Path,
) -> str:
    if not review_path.exists():
        raise GitHubPublishError(f"review file does not exist: {review_path}")

    review = review_path.read_text(encoding="utf-8").strip()
    heading = (
        f"{marker}\n"
        f"## Agent Reviewer Round {round_number:03d}\n\n"
        f"Repository: `{repo}`  \n"
        f"PR: `#{pr_number}`  \n"
        f"Run: `{run_id}`\n\n"
    )
    body = heading + review
    if len(body) <= MAX_COMMENT_CHARS:
        return body

    remaining = MAX_COMMENT_CHARS - len(heading) - 200
    if remaining < 1000:
        raise GitHubPublishError("review heading is unexpectedly too large to publish")
    truncated = review[:remaining].rstrip()
    return (
        heading
        + truncated
        + "\n\n---\n\nReview output was truncated for GitHub's comment size limit. "
        + f"Full local file: `{review_path}`\n"
    )


def list_issue_comments(owner: str, repo_name: str, issue_number: int, token: str) -> list[dict[str, Any]]:
    comments: list[dict[str, Any]] = []
    page = 1
    while True:
        query = urllib.parse.urlencode({"per_page": 100, "page": page})
        response = github_api(
            "GET",
            f"/repos/{owner}/{repo_name}/issues/{issue_number}/comments?{query}",
            token=token,
        )
        if not isinstance(response, list):
            raise GitHubPublishError("unexpected response while listing issue comments")
        comments.extend(response)
        if len(response) < 100:
            return comments
        page += 1


def github_api(
    method: str,
    path: str,
    *,
    token: str,
    payload: dict[str, Any] | None = None,
) -> Any:
    data: bytes | None = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        API_ROOT + path,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "agent-reviewer-local",
            "X-GitHub-Api-Version": os.environ.get("GITHUB_API_VERSION", DEFAULT_API_VERSION),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise GitHubPublishError(f"GitHub API {method} {path} failed: {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise GitHubPublishError(f"GitHub API {method} {path} failed: {exc.reason}") from exc
    if not raw:
        return None
    return json.loads(raw)


def get_token(token_env: str) -> str:
    token = os.environ.get(token_env) or os.environ.get("GH_TOKEN")
    if not token:
        raise GitHubPublishError(
            f"Missing GitHub token. Set {token_env}=<token> or GH_TOKEN=<token>."
        )
    return token


def split_repo(repo: str) -> tuple[str, str]:
    parts = repo.split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise GitHubPublishError(f"GitHub repo must be owner/name, got {repo!r}")
    return parts[0], parts[1]


def round_marker(*, run_id: str, round_number: int) -> str:
    return f"<!-- agent-reviewer:run={run_id};round={round_number:03d} -->"
