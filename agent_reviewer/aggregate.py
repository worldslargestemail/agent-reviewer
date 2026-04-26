"""Merge reviewer reports into a single review artifact."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .schema import Finding, ReviewReport, severity_rank


@dataclass(frozen=True)
class FindingGroup:
    """One merged finding, possibly seen by several reviewers."""

    key: tuple[str, int | None, str]
    findings: tuple[Finding, ...]

    @property
    def representative(self) -> Finding:
        return sorted(
            self.findings,
            key=lambda item: (severity_rank(item.severity), item.confidence or 0.0),
            reverse=True,
        )[0]

    @property
    def agents(self) -> tuple[str, ...]:
        return tuple(sorted({finding.agent for finding in self.findings}))

    @property
    def severity(self) -> str:
        return self.representative.severity


def group_findings(reports: list[ReviewReport]) -> list[FindingGroup]:
    """Group likely-duplicate findings by normalized location and title."""

    grouped: dict[tuple[str, int | None, str], list[Finding]] = defaultdict(list)
    for report in reports:
        for finding in report.findings:
            grouped[finding.fingerprint()].append(finding)

    groups = [
        FindingGroup(key=key, findings=tuple(findings))
        for key, findings in grouped.items()
    ]
    return sorted(
        groups,
        key=lambda group: (
            -severity_rank(group.severity),
            -len(group.agents),
            group.representative.file,
            group.representative.line or 0,
        ),
    )


def render_markdown(
    *,
    run_id: str,
    round_number: int,
    base: str,
    head: str,
    reports: list[ReviewReport],
    expected_agents: list[str],
    changed_files: list[str],
    load_errors: list[str],
) -> str:
    """Render the merged review as Markdown."""

    present_agents = {report.agent for report in reports}
    missing_agents = [agent for agent in expected_agents if agent not in present_agents]
    groups = group_findings(reports)

    lines: list[str] = [
        f"# Agent Review: {run_id} / Round {round_number:03d}",
        "",
        f"- Base: `{base}`",
        f"- Head: `{head}`",
        f"- Reviewers received: {len(reports)} / {len(expected_agents)}",
        f"- Changed files: {len(changed_files)}",
        "",
    ]

    if load_errors:
        lines.extend(["## Response Issues", ""])
        lines.extend(f"- {error}" for error in load_errors)
        lines.append("")

    if missing_agents:
        lines.extend(
            [
                "## Waiting On",
                "",
                ", ".join(f"`{agent}`" for agent in missing_agents),
                "",
            ]
        )

    if not groups:
        lines.extend(
            [
                "## Findings",
                "",
                "No findings were reported yet.",
                "",
            ]
        )
    else:
        lines.extend(["## Findings", ""])
        for index, group in enumerate(groups, start=1):
            finding = group.representative
            location = finding.file
            if finding.line is not None:
                location = f"{location}:{finding.line}"
            lines.extend(
                [
                    f"### {index}. [{finding.severity.upper()}] {finding.title}",
                    "",
                    f"- Location: `{location}`",
                    f"- Reviewers: {', '.join(f'`{agent}`' for agent in group.agents)}",
                ]
            )
            if finding.confidence is not None:
                lines.append(f"- Confidence: {finding.confidence:.2f}")
            lines.extend(["", finding.body.strip(), ""])
            if finding.suggestion:
                lines.extend(["Suggested fix:", "", finding.suggestion.strip(), ""])

    if reports:
        lines.extend(["## Reviewer Summaries", ""])
        for report in sorted(reports, key=lambda item: item.agent):
            summary = report.summary.strip() or "No summary provided."
            lines.extend([f"- `{report.agent}`: {summary}"])
        lines.append("")

    if changed_files:
        lines.extend(["## Changed Files", ""])
        lines.extend(f"- `{path}`" for path in changed_files)
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def write_review_markdown(
    *,
    output_dir: Path,
    run_id: str,
    round_number: int,
    reports: list[ReviewReport],
    expected_agents: list[str],
    changed_files: list[str],
    base: str,
    head: str,
    load_errors: list[str],
) -> Path:
    """Write the merged review Markdown into the round directory."""

    markdown = render_markdown(
        run_id=run_id,
        round_number=round_number,
        base=base,
        head=head,
        reports=reports,
        expected_agents=expected_agents,
        changed_files=changed_files,
        load_errors=load_errors,
    )
    output_path = output_dir / "review.md"
    output_path.write_text(markdown, encoding="utf-8")
    return output_path
