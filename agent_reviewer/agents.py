"""Reviewer agent definitions.

The dispatcher treats each reviewer as a narrow lens over the same diff. The
first backend is deliberately human-friendly: it writes one prompt per reviewer
so a person, LLM, or future worker process can answer with the same schema.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReviewerSpec:
    """A focused reviewer role."""

    name: str
    display_name: str
    focus: str
    questions: tuple[str, ...]


DEFAULT_REVIEWERS: dict[str, ReviewerSpec] = {
    "correctness": ReviewerSpec(
        name="correctness",
        display_name="Correctness Reviewer",
        focus="Find behavior changes, edge cases, broken invariants, and logic bugs.",
        questions=(
            "Can the new code produce wrong results for valid inputs?",
            "Are there off-by-one, null/empty, ordering, or unit-conversion errors?",
            "Does the change preserve existing public contracts?",
        ),
    ),
    "tests": ReviewerSpec(
        name="tests",
        display_name="Test Coverage Reviewer",
        focus="Find missing tests and weak verification for the changed behavior.",
        questions=(
            "Which changed behavior is not covered by tests?",
            "Are failure modes and edge cases represented?",
            "Would a regression in this code be caught quickly?",
        ),
    ),
    "performance": ReviewerSpec(
        name="performance",
        display_name="Performance Reviewer",
        focus="Find avoidable scaling, memory, IO, or solver-runtime regressions.",
        questions=(
            "Does the diff add nested work over large inputs?",
            "Are expensive computations repeated unnecessarily?",
            "Could this change increase solver or data-processing time materially?",
        ),
    ),
    "maintainability": ReviewerSpec(
        name="maintainability",
        display_name="Maintainability Reviewer",
        focus="Find confusing structure, hidden coupling, brittle APIs, or unclear ownership.",
        questions=(
            "Is the new code understandable in the local style?",
            "Does it create abstraction or configuration debt?",
            "Are names, boundaries, and error messages clear enough for the next maintainer?",
        ),
    ),
    "security": ReviewerSpec(
        name="security",
        display_name="Security Reviewer",
        focus="Find injection, unsafe file/network handling, secret leakage, and trust-boundary bugs.",
        questions=(
            "Does the change execute user-controlled strings or paths unsafely?",
            "Could secrets or sensitive data be logged or committed?",
            "Are external inputs validated before use?",
        ),
    ),
}


def select_reviewers(names: list[str] | None) -> list[ReviewerSpec]:
    """Return reviewer specs by name, preserving the requested order."""

    if not names:
        return list(DEFAULT_REVIEWERS.values())

    unknown = [name for name in names if name not in DEFAULT_REVIEWERS]
    if unknown:
        available = ", ".join(sorted(DEFAULT_REVIEWERS))
        raise ValueError(
            f"Unknown reviewer(s): {', '.join(unknown)}. Available reviewers: {available}"
        )

    return [DEFAULT_REVIEWERS[name] for name in names]

