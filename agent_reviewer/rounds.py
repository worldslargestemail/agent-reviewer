"""Review round path helpers."""

from __future__ import annotations

import re
from pathlib import Path


SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class RoundError(ValueError):
    """Raised when a review round path or id is invalid."""


def validate_slug(value: str, *, label: str) -> str:
    if not SLUG_RE.match(value) or value in {".", ".."}:
        raise RoundError(
            f"Invalid {label}: {value!r}. Use letters, numbers, dots, underscores, or hyphens."
        )
    return value


def round_name(number: int) -> str:
    if number < 1:
        raise RoundError("round number must be >= 1")
    return f"{number:03d}"


def rounds_root(run_dir: Path) -> Path:
    return run_dir / "rounds"


def get_round_dir(run_dir: Path, number: int) -> Path:
    return rounds_root(run_dir) / round_name(number)


def create_round_dirs(run_dir: Path, number: int) -> tuple[Path, Path, Path]:
    round_dir = get_round_dir(run_dir, number)
    prompts_dir = round_dir / "prompts"
    responses_dir = round_dir / "responses"
    round_dir.mkdir(parents=True, exist_ok=False)
    prompts_dir.mkdir()
    responses_dir.mkdir()
    return round_dir, prompts_dir, responses_dir


def latest_round_number(run_dir: Path) -> int:
    root = rounds_root(run_dir)
    numbers: list[int] = []
    if root.exists():
        for child in root.iterdir():
            if child.is_dir() and child.name.isdigit():
                numbers.append(int(child.name))
    if not numbers:
        raise RoundError(f"No rounds found under {run_dir}")
    return max(numbers)


def default_runs_root() -> Path:
    return Path(__file__).resolve().parents[1] / "runs"


def default_run_parent(repo_root: Path, output_dir: str | None) -> Path:
    if output_dir:
        return Path(output_dir).expanduser().resolve()
    return default_runs_root() / validate_slug(repo_root.name, label="repo name")
