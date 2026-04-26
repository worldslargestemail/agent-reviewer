"""Small git wrapper used by the agent reviewer CLI."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .agents import ReviewerSpec


class GitError(RuntimeError):
    """Raised when a git command fails."""


def git_command(root: Path, args: list[str]) -> list[str]:
    """Build a git command that trusts only the working repo path for this call."""

    safe_root = root.resolve().as_posix()
    return ["git", "-c", f"safe.directory={safe_root}", *args]


def run_git(root: Path, args: list[str]) -> str:
    """Run git in root and return stdout."""

    proc = subprocess.run(
        git_command(root, args),
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise GitError(f"git {' '.join(args)} failed: {detail}")
    return proc.stdout


def nearest_git_container(cwd: Path) -> Path:
    """Return cwd or the nearest parent that contains a .git entry."""

    start = cwd.resolve()
    if start.is_file():
        start = start.parent
    for candidate in (start, *start.parents):
        if (candidate / ".git").exists():
            return candidate
    return start


def repo_root(cwd: Path) -> Path:
    initial_root = nearest_git_container(cwd)
    output = run_git(initial_root, ["rev-parse", "--show-toplevel"])
    return Path(output.strip()).resolve()

def short_rev(root: Path, ref: str) -> str:
    return run_git(root, ["rev-parse", "--short", ref]).strip()


def ref_exists(root: Path, ref: str) -> bool:
    proc = subprocess.run(
        git_command(root, ["rev-parse", "--verify", "--quiet", ref]),
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def default_base_ref(root: Path) -> str:
    for ref in ("main", "master"):
        if ref_exists(root, ref):
            return ref
    raise GitError("Could not infer base ref; pass --base explicitly.")


def remote_url(root: Path) -> str | None:
    try:
        value = run_git(root, ["remote", "get-url", "origin"]).strip()
    except GitError:
        return None
    return value or None


def diff_text(root: Path, base: str, head: str) -> str:
    return run_git(root, ["diff", "--find-renames", "--find-copies", f"{base}...{head}"])


def changed_files(root: Path, base: str, head: str) -> list[str]:
    output = run_git(
        root,
        [
            "diff",
            "--name-only",
            "--diff-filter=ACMRT",
            f"{base}...{head}",
        ],
    )
    return [line.strip() for line in output.splitlines() if line.strip()]


def branch_exists(root: Path, name: str) -> bool:
    proc = subprocess.run(
        git_command(root, ["rev-parse", "--verify", "--quiet", name]),
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def create_agent_branches(
    root: Path,
    run_id: str,
    reviewers: list[ReviewerSpec],
    start_point: str,
) -> dict[str, str]:
    """Create one local branch per reviewer at start_point."""

    branches: dict[str, str] = {}
    created: list[str] = []
    try:
        for reviewer in reviewers:
            branch_name = f"agent-review/{run_id}/{reviewer.name}"
            if branch_exists(root, branch_name):
                raise GitError(f"branch already exists: {branch_name}")
            run_git(root, ["branch", branch_name, start_point])
            created.append(branch_name)
            branches[reviewer.name] = branch_name
    except GitError:
        for branch_name in created:
            subprocess.run(
                git_command(root, ["branch", "-D", branch_name]),
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
            )
        raise
    return branches

