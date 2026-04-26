"""CLI entrypoint for the agent reviewer prototype."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from .agents import ReviewerSpec, select_reviewers
from .aggregate import write_review_markdown
from .git_tools import (
    GitError,
    changed_files,
    create_agent_branches,
    diff_text,
    remote_url,
    repo_root,
    short_rev,
)
from .human_tool import write_human_prompts
from .schema import ReviewReport, load_reports


DEFAULT_OUTPUT_DIR = ".agent-reviews"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-reviewer",
        description="Dispatch focused reviewer prompts and merge their reports.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    start = subparsers.add_parser("start", help="Create a new review run.")
    start.add_argument("--base", default="main", help="Base ref to diff against.")
    start.add_argument("--head", default="HEAD", help="Head ref to review.")
    start.add_argument(
        "--agent",
        action="append",
        dest="agents",
        help="Reviewer to dispatch. Repeat to select multiple. Defaults to all.",
    )
    start.add_argument(
        "--output-dir",
        default=DEFAULT_OUTPUT_DIR,
        help="Directory where review runs are written.",
    )
    start.add_argument(
        "--branch-mode",
        choices=("none", "local"),
        default="none",
        help="Use 'local' to create one local branch per reviewer.",
    )
    start.add_argument(
        "--force-run-id",
        help="Stable run id for demos/tests. Normally generated automatically.",
    )

    aggregate = subparsers.add_parser(
        "aggregate", help="Merge reviewer JSON responses into review.md."
    )
    aggregate.add_argument("run_dir", help="Path to an existing review run directory.")

    return parser


def start_review(args: argparse.Namespace) -> int:
    cwd = Path.cwd()
    try:
        root = repo_root(cwd)
        head_short = short_rev(root, args.head)
        diff = diff_text(root, args.base, args.head)
        files = changed_files(root, args.base, args.head)
        origin = remote_url(root)
    except GitError as exc:
        raise SystemExit(f"git error: {exc}") from exc

    reviewers = select_reviewers(args.agents)
    run_id = args.force_run_id or make_run_id(head_short)
    run_dir = root / args.output_dir / run_id
    prompts_dir = run_dir / "prompts"
    responses_dir = run_dir / "responses"
    run_dir.mkdir(parents=True, exist_ok=False)
    prompts_dir.mkdir()
    responses_dir.mkdir()

    diff_path = run_dir / "diff.patch"
    diff_path.write_text(diff, encoding="utf-8")

    branches: dict[str, str] = {}
    if args.branch_mode == "local":
        try:
            branches = create_agent_branches(root, run_id, reviewers, args.head)
        except GitError as exc:
            raise SystemExit(f"could not create local agent branches: {exc}") from exc

    manifest = build_manifest(
        run_id=run_id,
        repo_root=root,
        remote=origin,
        base=args.base,
        head=args.head,
        head_short=head_short,
        reviewers=reviewers,
        changed_files=files,
        branch_mode=args.branch_mode,
        branches=branches,
    )
    manifest_path = run_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    write_human_prompts(
        prompts_dir=prompts_dir,
        responses_dir=responses_dir,
        diff_path=diff_path,
        reviewers=reviewers,
        manifest=manifest,
    )

    print(f"Created review run: {run_dir}")
    print(f"Prompts: {prompts_dir}")
    print(f"Responses: {responses_dir}")
    print("Next: fill response JSON files, then run:")
    print(f"  python -m tools.agent_reviewer.dispatch aggregate {run_dir}")
    return 0


def aggregate_review(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).resolve()
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"missing manifest: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_agents = [agent["name"] for agent in manifest["reviewers"]]
    reports = load_reports(run_dir / "responses")
    output_path = write_review_markdown(
        run_dir=run_dir,
        reports=reports,
        expected_agents=expected_agents,
        changed_files=manifest.get("changed_files", []),
        base=manifest["base"],
        head=manifest["head"],
    )
    print(f"Wrote merged review: {output_path}")
    print(f"Loaded reports: {len(reports)} / {len(expected_agents)}")
    return 0


def make_run_id(head_short: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{timestamp}-{head_short}"


def build_manifest(
    *,
    run_id: str,
    repo_root: Path,
    remote: str | None,
    base: str,
    head: str,
    head_short: str,
    reviewers: list[ReviewerSpec],
    changed_files: list[str],
    branch_mode: str,
    branches: dict[str, str],
) -> dict[str, object]:
    return {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "repo_root": str(repo_root),
        "remote": remote,
        "base": base,
        "head": head,
        "head_short": head_short,
        "changed_files": changed_files,
        "branch_mode": branch_mode,
        "branches": branches,
        "reviewers": [
            {
                "name": reviewer.name,
                "display_name": reviewer.display_name,
                "focus": reviewer.focus,
                "questions": list(reviewer.questions),
            }
            for reviewer in reviewers
        ],
    }


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "start":
        return start_review(args)
    if args.command == "aggregate":
        return aggregate_review(args)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

