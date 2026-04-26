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
        return (self.file, self.line, title_key[:80])


@dataclass(frozen=True)
class ReviewReport:
    """A reviewer response."""

    agent: str
    summary: str
    findings: tuple[Finding, ...]


def load_reports(responses_dir: Path) -> list[ReviewReport]:
    """Load all non-empty JSON reports from a responses directory."""

    reports: list[ReviewReport] = []
    for path in sorted(responses_dir.glob("*.json")):
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            continue
        data = json.loads(raw)
        report = report_from_dict(data, fallback_agent=path.stem)
        if report.summary or report.findings:
            reports.append(report)
    return reports


def report_from_dict(data: dict[str, Any], *, fallback_agent: str) -> ReviewReport:
    agent = str(data.get("agent") or fallback_agent)
    findings = tuple(
        finding_from_dict(item, agent=agent)
        for item in data.get("findings", [])
        if isinstance(item, dict)
    )
    return ReviewReport(
        agent=agent,
        summary=str(data.get("summary") or ""),
        findings=findings,
    )


def finding_from_dict(data: dict[str, Any], *, agent: str) -> Finding:
    severity = str(data.get("severity") or "medium").lower()
    if severity not in SEVERITY_RANK:
        severity = "medium"

    line = data.get("line")
    if line in ("", None):
        parsed_line = None
    else:
        parsed_line = int(line)

    confidence = data.get("confidence")
    parsed_confidence: float | None
    if confidence in ("", None):
        parsed_confidence = None
    else:
        parsed_confidence = max(0.0, min(1.0, float(confidence)))

    return Finding(
        agent=agent,
        title=str(data.get("title") or "Untitled finding"),
        severity=severity,
        file=str(data.get("file") or "unknown"),
        line=parsed_line,
        body=str(data.get("body") or ""),
        suggestion=_optional_str(data.get("suggestion")),
        confidence=parsed_confidence,
    )


def _optional_str(value: Any) -> str | None:
    if value in ("", None):
        return None
    return str(value)

