"""Structured review report schema."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SEVERITY_RANK = {
    "critical": 5,
    "high": 4,
    "medium": 3,
    "low": 2,
    "nit": 1,
}

SEVERITY_ALIASES = {
    "blocker": "critical",
    "p0": "critical",
    "p1": "high",
    "p2": "medium",
    "p3": "low",
    "info": "low",
}


def severity_rank(value: str) -> int:
    return SEVERITY_RANK.get(value.lower(), 0)


@dataclass(frozen=True)
class Finding:
    """One concrete review finding."""

    agent: str
    title: str
    severity: str
    file: str
    body: str
    line: int | None = None
    suggestion: str | None = None
    confidence: float | None = None

    def fingerprint(self) -> tuple[str, int | None, str]:
        title_key = re.sub(r"[^a-z0-9]+", "-", self.title.lower()).strip("-")
        file_key = self.file.replace("\\", "/").lower().strip()
        return (file_key, self.line, title_key[:80])


@dataclass(frozen=True)
class ReviewReport:
    """A reviewer response."""

    agent: str
    summary: str
    findings: tuple[Finding, ...]


@dataclass(frozen=True)
class ReportLoadResult:
    """Loaded reports plus non-fatal response errors."""

    reports: tuple[ReviewReport, ...]
    errors: tuple[str, ...]


def load_reports(responses_dir: Path, expected_agents: list[str]) -> ReportLoadResult:
    """Load expected JSON reports without letting one bad file abort the merge."""

    reports: list[ReviewReport] = []
    errors: list[str] = []

    for agent in expected_agents:
        path = responses_dir / f"{agent}.json"
        if not path.exists():
            continue
        raw = path.read_text(encoding="utf-8-sig").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("top-level JSON must be an object")
            report = report_from_dict(data, expected_agent=agent)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            errors.append(f"{path.name}: {exc}")
            continue
        if report.summary or report.findings:
            reports.append(report)

    extra_files = sorted(
        path.name for path in responses_dir.glob("*.json") if path.stem not in expected_agents
    )
    for name in extra_files:
        errors.append(f"{name}: ignored because it is not an expected reviewer response")

    return ReportLoadResult(reports=tuple(reports), errors=tuple(errors))


def report_from_dict(data: dict[str, Any], *, expected_agent: str) -> ReviewReport:
    embedded_agent = str(data.get("agent") or expected_agent).strip()
    if embedded_agent and embedded_agent != expected_agent:
        raise ValueError(
            f"embedded agent {embedded_agent!r} does not match response slot {expected_agent!r}"
        )

    findings = tuple(
        finding_from_dict(item, agent=expected_agent)
        for item in data.get("findings", [])
        if isinstance(item, dict)
    )
    return ReviewReport(
        agent=expected_agent,
        summary=str(data.get("summary") or ""),
        findings=findings,
    )


def finding_from_dict(data: dict[str, Any], *, agent: str) -> Finding:
    return Finding(
        agent=agent,
        title=str(data.get("title") or "Untitled finding").strip(),
        severity=normalize_severity(data.get("severity")),
        file=str(data.get("file") or "unknown").strip(),
        line=normalize_line(data.get("line")),
        body=str(data.get("body") or "").strip(),
        suggestion=_optional_str(data.get("suggestion")),
        confidence=normalize_confidence(data.get("confidence")),
    )


def normalize_severity(value: Any) -> str:
    raw = str(value or "medium").strip().lower()
    raw = SEVERITY_ALIASES.get(raw, raw)
    if raw not in SEVERITY_RANK:
        return "medium"
    return raw


def normalize_line(value: Any) -> int | None:
    if value in ("", None):
        return None
    if isinstance(value, str) and not value.strip().isdigit():
        raise ValueError(f"line must be an integer, got {value!r}")
    parsed = int(value)
    if parsed < 1:
        raise ValueError(f"line must be >= 1, got {parsed}")
    return parsed


def normalize_confidence(value: Any) -> float | None:
    if value in ("", None):
        return None
    parsed = float(value)
    if parsed > 1.0 and parsed <= 100.0:
        parsed = parsed / 100.0
    if parsed < 0.0 or parsed > 1.0:
        raise ValueError(f"confidence must be between 0 and 1 or 0 and 100, got {value!r}")
    return parsed


def _optional_str(value: Any) -> str | None:
    if value in ("", None):
        return None
    return str(value).strip()

