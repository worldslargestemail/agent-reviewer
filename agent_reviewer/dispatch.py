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
    default_base_ref,
    diff_text,
    remote_url,
    repo_root,
    short_rev,
)
from .github_comments import GitHubCommentError, write_github_comments
from .github_publish import GitHubPublishError, publish_round_review
from .human_tool import write_human_comment_template, write_human_prompts
from .rounds import (
    RoundError,
    create_round_dirs,
    default_run_parent,
    get_round_dir,
    latest_round_number,
    validate_slug,
)
from .schema import load_reports


DEFAULT_HEAD = "HEAD"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-reviewer",
        description="Dispatch focused reviewer prompts and merge their reports.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    start = subparsers.add_parser("start", help="Create a new review run and round 001.")
    start.add_argument("--repo", default=".", help="Target git repository to review.")
    start.add_argument("--base", help="Base ref to diff against. Defaults to main, then master.")
    start.add_argument("--head", default=DEFAULT_HEAD, help="Head ref to review.")
    start.add_argument(
        "--agent",
        action="append",
        dest="agents",
        help="Reviewer to dispatch. Repeat to select multiple. Defaults to all.",
    )
    start.add_argument(
        "--output-dir",
        help="Directory for review runs. Defaults to this tool repo's runs/<repo-name>.",
    )
    start.add_argument(
        "--branch-mode",
        choices=("none", "local"),
        default="none",
        help="Use 'local' to create one local branch per reviewer in the target repo.",
    )
    start.add_argument(
        "--force-run-id",
        help="Stable run id for demos/tests. Must be a safe slug.",
    )
    start.add_argument("--github-repo", help="GitHub repo in owner/name form for comment import/publish.")
    start.add_argument("--pr", type=int, help="GitHub pull request number for comment import/publish.")

    new_round = subparsers.add_parser("new-round", help="Create the next review round.")
    new_round.add_argument("run_dir", help="Path to an existing review run directory.")
    new_round.add_argument(
        "--agent",
        action="append",
        dest="agents",
        help="Reviewer to dispatch this round. Defaults to the run's original reviewers.",
    )

    aggregate = subparsers.add_parser(
        "aggregate", help="Merge reviewer JSON responses into the round review.md."
    )
    aggregate.add_argument("run_dir", help="Path to an existing review run directory.")
    aggregate.add_argument("--round", type=int, help="Round number. Defaults to latest round.")

    comments = subparsers.add_parser(
        "import-github-comments", help="Import GitHub PR comments into a round."
    )
    comments.add_argument("run_dir", help="Path to an existing review run directory.")
    comments.add_argument("--round", type=int, help="Round number. Defaults to latest round.")
    comments.add_argument("--github-repo", help="GitHub repo in owner/name form.")
    comments.add_argument("--pr", type=int, help="GitHub pull request number.")

    publish = subparsers.add_parser(
        "publish-github-review", help="Publish a round review.md to the GitHub PR conversation."
    )
    publish.add_argument("run_dir", help="Path to an existing review run directory.")
    publish.add_argument("--round", type=int, help="Round number. Defaults to latest round.")
    publish.add_argument("--github-repo", help="GitHub repo in owner/name form.")
    publish.add_argument("--pr", type=int, help="GitHub pull request number.")
    publish.add_argument(
        "--token-env",
        default="GITHUB_TOKEN",
        help="Environment variable containing a GitHub token. GH_TOKEN is also accepted.",
    )
    publish.add_argument(
        "--new-comment",
        action="store_true",
        help="Always create a new PR comment instead of updating this round's previous comment.",
    )

    return parser


def start_review(args: argparse.Namespace) -> int:
    target = Path(args.repo).expanduser().resolve()
    try:
        root = repo_root(target)
        base = args.base or default_base_ref(root)
        head_short = short_rev(root, args.head)
        diff = diff_text(root, base, args.head)
        files = changed_files(root, base, args.head)
        origin = remote_url(root)
    except GitError as exc:
        raise SystemExit(f"git error: {exc}") from exc

    reviewers = select_reviewers(args.agents)
    run_id = validate_slug(args.force_run_id or make_run_id(head_short), label="run id")
    run_parent = default_run_parent(root, args.output_dir)
    run_dir = run_parent / run_id
    run_dir.mkdir(parents=True, exist_ok=False)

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
        base=base,
        head=args.head,
        head_short=head_short,
        reviewers=reviewers,
        changed_files=files,
        branch_mode=args.branch_mode,
        branches=branches,
        github_repo=args.github_repo,
        pr_number=args.pr,
    )
    write_manifest(run_dir, manifest)
    round_dir = initialize_round(
        run_dir=run_dir,
        manifest=manifest,
        reviewers=reviewers,
        round_number=1,
        diff_path=diff_path,
    )

    print(f"Created review run: {run_dir}")
    print(f"Round 001: {round_dir}")
    print(f"Human comments: {round_dir / 'human.md'}")
    if manifest.get("github"):
        print("GitHub comments can be imported with:")
        print(f"  agent-reviewer import-github-comments {run_dir} --round 1")
        print("Round review can be published with:")
        print(f"  agent-reviewer publish-github-review {run_dir} --round 1")
    print("Next after reviewer responses are filled:")
    print(f"  agent-reviewer aggregate {run_dir} --round 1")
    return 0


def new_review_round(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).expanduser().resolve()
    manifest = read_manifest(run_dir)
    round_number = latest_round_number(run_dir) + 1
    reviewers = select_reviewers(args.agents or [agent["name"] for agent in manifest["reviewers"]])
    previous_round = get_round_dir(run_dir, round_number - 1)
    previous_review = previous_round / "review.md"
    round_dir = initialize_round(
        run_dir=run_dir,
        manifest=manifest,
        reviewers=reviewers,
        round_number=round_number,
        diff_path=run_dir / "diff.patch",
        previous_review_path=previous_review if previous_review.exists() else None,
    )
    print(f"Created round {round_number:03d}: {round_dir}")
    print(f"Human comments: {round_dir / 'human.md'}")
    return 0


def aggregate_review(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).expanduser().resolve()
    manifest = read_manifest(run_dir)
    round_number = args.round or latest_round_number(run_dir)
    round_dir = get_round_dir(run_dir, round_number)
    expected_agents = [agent["name"] for agent in manifest["reviewers"]]
    result = load_reports(round_dir / "responses", expected_agents)
    output_path = write_review_markdown(
        output_dir=round_dir,
        run_id=manifest["run_id"],
        round_number=round_number,
        reports=list(result.reports),
        expected_agents=expected_agents,
        changed_files=manifest.get("changed_files", []),
        base=manifest["base"],
        head=manifest["head"],
        load_errors=list(result.errors),
    )
    print(f"Wrote merged review: {output_path}")
    print(f"Loaded reports: {len(result.reports)} / {len(expected_agents)}")
    if result.errors:
        print(f"Response issues: {len(result.errors)}")
    return 0


def github_target_from_args(args: argparse.Namespace, manifest: dict[str, object]) -> tuple[str, int]:
    github = manifest.get("github") if isinstance(manifest.get("github"), dict) else {}
    repo = args.github_repo or github.get("repo")
    pr_number = args.pr or github.get("pr")
    if not repo or not pr_number:
        raise SystemExit("Provide --github-repo and --pr, or start the run with them.")
    return str(repo), int(pr_number)


def import_github_comments(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).expanduser().resolve()
    manifest = read_manifest(run_dir)
    repo, pr_number = github_target_from_args(args, manifest)
    round_number = args.round or latest_round_number(run_dir)
    round_dir = get_round_dir(run_dir, round_number)
    output_path = round_dir / "github_comments.md"
    try:
        write_github_comments(output_path, repo=repo, pr_number=pr_number)
    except GitHubCommentError as exc:
        raise SystemExit(f"GitHub comment import failed: {exc}") from exc
    print(f"Imported GitHub comments: {output_path}")
    return 0


def publish_github_review(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).expanduser().resolve()
    manifest = read_manifest(run_dir)
    repo, pr_number = github_target_from_args(args, manifest)
    round_number = args.round or latest_round_number(run_dir)
    review_path = get_round_dir(run_dir, round_number) / "review.md"
    try:
        published = publish_round_review(
            repo=repo,
            pr_number=pr_number,
            run_id=str(manifest["run_id"]),
            round_number=round_number,
            review_path=review_path,
            token_env=args.token_env,
            update_existing=not args.new_comment,
        )
    except GitHubPublishError as exc:
        raise SystemExit(f"GitHub publish failed: {exc}") from exc
    print(
        f"{published.action.capitalize()} GitHub PR comment "
        f"#{published.comment_id}: {published.html_url or '(no URL returned)'}"
    )
    return 0


def initialize_round(
    *,
    run_dir: Path,
    manifest: dict[str, object],
    reviewers: list[ReviewerSpec],
    round_number: int,
    diff_path: Path,
    previous_review_path: Path | None = None,
) -> Path:
    round_dir, prompts_dir, responses_dir = create_round_dirs(run_dir, round_number)
    human_comments_path = round_dir / "human.md"
    github_comments_path = round_dir / "github_comments.md"
    write_human_comment_template(human_comments_path, round_number=round_number)
    if manifest.get("github"):
        github_comments_path.write_text(
            "# GitHub Comments\n\nRun `agent-reviewer import-github-comments` to populate this file.\n",
            encoding="utf-8",
        )
    write_human_prompts(
        prompts_dir=prompts_dir,
        responses_dir=responses_dir,
        diff_path=diff_path,
        human_comments_path=human_comments_path,
        github_comments_path=github_comments_path,
        reviewers=reviewers,
        manifest=manifest,
        round_number=round_number,
        previous_review_path=previous_review_path,
    )
    return round_dir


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
    github_repo: str | None,
    pr_number: int | None,
) -> dict[str, object]:
    manifest: dict[str, object] = {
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
    if github_repo or pr_number:
        if not github_repo or not pr_number:
            raise SystemExit("Use --github-repo and --pr together.")
        manifest["github"] = {"repo": github_repo, "pr": pr_number}
    return manifest


def read_manifest(run_dir: Path) -> dict[str, object]:
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"missing manifest: {manifest_path}")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def write_manifest(run_dir: Path, manifest: dict[str, object]) -> None:
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "start":
            return start_review(args)
        if args.command == "new-round":
            return new_review_round(args)
        if args.command == "aggregate":
            return aggregate_review(args)
        if args.command == "import-github-comments":
            return import_github_comments(args)
        if args.command == "publish-github-review":
            return publish_github_review(args)
    except RoundError as exc:
        raise SystemExit(str(exc)) from exc
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
