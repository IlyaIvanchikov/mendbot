from __future__ import annotations

import json
import os
from datetime import datetime


class ReportManager:
    """Saves markdown reports for each pipeline stage to disk under reports/<TICKET_KEY>/ directory."""

    def __init__(self, base_dir: str = "reports"):
        self.base_dir = base_dir

    def _ticket_dir(self, ticket_key: str) -> str:
        """Ensure the reports/<ticket_key>/ directory exists and return its path."""
        path = os.path.join(self.base_dir, ticket_key)
        os.makedirs(path, exist_ok=True)
        return path

    def attachments_dir(self, ticket_key: str) -> str:
        """Ensure reports/<ticket_key>/attachments/ exists and return its path."""
        d = os.path.join(self._ticket_dir(ticket_key), "attachments")
        os.makedirs(d, exist_ok=True)
        return d

    def _write(self, ticket_key: str, filename: str, content: str) -> str:
        """Write content to a file inside the ticket's report directory and return the file path."""
        dir_path = self._ticket_dir(ticket_key)
        file_path = os.path.join(dir_path, filename)
        with open(file_path, "w") as f:
            f.write(content)
        return file_path

    def save_ticket_info(
        self,
        ticket_key: str,
        summary: str,
        repo_name: str,
        base_branch: str,
        fix_version: str | None = None,
        sentry_url: str | None = None,
        attachments: list | None = None,
        skipped_attachments: list | None = None,
    ) -> str:
        """Save 01-ticket.md with basic ticket metadata (key, repo, branch, etc.)."""
        lines = [
            f"# {ticket_key} — Ticket Info",
            f"**Generated:** {datetime.now().isoformat(timespec='seconds')}",
            "",
            f"**Ticket:** {ticket_key}",
            f"**Summary:** {summary}",
            f"**Repo:** {repo_name}",
            f"**Branch:** {base_branch}",
            f"**Fix Version:** {fix_version or 'N/A'}",
            f"**Sentry:** {sentry_url or 'N/A'}",
        ]
        if attachments or skipped_attachments:
            lines.append("")
            lines.append("## Attachments")
            if attachments:
                lines.append(f"Downloaded ({len(attachments)}):")
                for a in attachments:
                    kb = a.size / 1024
                    lines.append(f"- {a.filename} ({a.mime}, {kb:.0f} KB)")
            if skipped_attachments:
                lines.append(f"Skipped ({len(skipped_attachments)}):")
                for s in skipped_attachments:
                    lines.append(f"- {s.filename} — {s.reason}")
        return self._write(ticket_key, "01-ticket.md", "\n".join(lines) + "\n")

    def save_sentry_context(self, ticket_key: str, sentry_context: str) -> str:
        """Save 01b-sentry.md with formatted Sentry data (request body, headers, extra context)."""
        lines = [
            f"# {ticket_key} — Sentry Context",
            f"**Generated:** {datetime.now().isoformat(timespec='seconds')}",
            "",
            sentry_context,
        ]
        return self._write(ticket_key, "01b-sentry.md", "\n".join(lines) + "\n")

    def save_review(self, ticket_key: str, review_text: str) -> str:
        """Save 03b-review.md with review findings."""
        lines = [
            f"# {ticket_key} — Review Report",
            f"**Generated:** {datetime.now().isoformat(timespec='seconds')}",
            "",
            review_text,
        ]
        return self._write(ticket_key, "03b-review.md", "\n".join(lines) + "\n")

    def get_review_path(self, ticket_key: str) -> str:
        """Return the file path for the review report."""
        return os.path.join(self._ticket_dir(ticket_key), "03b-review.md")

    def save_diagnosis(self, ticket_key: str, diagnosis_text: str) -> str:
        """Save 02-diagnosis.md with Claude's bug analysis."""
        lines = [
            f"# {ticket_key} — Diagnosis Report",
            f"**Generated:** {datetime.now().isoformat(timespec='seconds')}",
            "",
            diagnosis_text,
        ]
        return self._write(ticket_key, "02-diagnosis.md", "\n".join(lines) + "\n")

    def save_fix_summary(
        self,
        ticket_key: str,
        diagnosis_text: str,
        verification_results: dict[str, str] | dict[str, dict[str, str]],
    ) -> str:
        """Save 03-fix-summary.md with diagnosis + verification results.

        verification_results can be:
        - flat dict: {"lint": "passed", "tsc": "passed"} (single repo)
        - nested dict: {"repo-name": {"lint": "passed"}} (multi repo)
        """
        lines = [
            f"# {ticket_key} — Fix Summary",
            f"**Generated:** {datetime.now().isoformat(timespec='seconds')}",
            "",
            "## Diagnosis",
            diagnosis_text,
            "",
            "## Verification",
        ]
        if not verification_results:
            lines.append("- No verification steps ran")
        elif any(isinstance(v, dict) for v in verification_results.values()):
            # Multi-repo: nested dict
            for repo_name, repo_results in verification_results.items():
                lines.append(f"### {repo_name}")
                for tool, status in repo_results.items():
                    emoji = "✅" if "passed" in status else "⚠️"
                    lines.append(f"- {tool}: {emoji} {status}")
        else:
            # Single-repo: flat dict
            for tool, status in verification_results.items():
                emoji = "✅" if "passed" in status else "⚠️"
                lines.append(f"- {tool}: {emoji} {status}")
        return self._write(ticket_key, "03-fix-summary.md", "\n".join(lines) + "\n")

    def save_result(
        self,
        ticket_key: str,
        outcome: str,
        pr_url: str | list[str] | None = None,
        branch_name: str | None = None,
        base_branch: str | None = None,
        error_message: str | None = None,
    ) -> str:
        """Save 04-result.md with final pipeline outcome."""
        lines = [
            f"# {ticket_key} — Pipeline Result",
            f"**Generated:** {datetime.now().isoformat(timespec='seconds')}",
            "",
            f"**Outcome:** {outcome}",
        ]
        if pr_url:
            if isinstance(pr_url, list):
                for url in pr_url:
                    lines.append(f"**PR:** {url}")
            else:
                lines.append(f"**PR:** {pr_url}")
        if branch_name:
            lines.append(f"**Branch:** {branch_name} → {base_branch or 'unknown'}")
        if error_message:
            lines.append(f"**Error:** {error_message}")
        return self._write(ticket_key, "04-result.md", "\n".join(lines) + "\n")

    def get_diagnosis_path(self, ticket_key: str) -> str:
        """Return the file path for the diagnosis report."""
        return os.path.join(self._ticket_dir(ticket_key), "02-diagnosis.md")

    def get_fix_summary_path(self, ticket_key: str) -> str:
        """Return the file path for the fix summary report."""
        return os.path.join(self._ticket_dir(ticket_key), "03-fix-summary.md")

    def save_metrics(self, ticket_key: str, metrics_text: str) -> str:
        """Save 05-metrics.md with pipeline metrics (tokens, timing, cost)."""
        return self._write(ticket_key, "05-metrics.md", metrics_text)

    def get_metrics_path(self, ticket_key: str) -> str:
        """Return the file path for the metrics report."""
        return os.path.join(self._ticket_dir(ticket_key), "05-metrics.md")

    def save_failure_context(
        self,
        ticket_key: str,
        stage: str,
        outcome: str,
        error_type: str,
        error_message: str,
        context: dict | None = None,
    ) -> str:
        """Save failure-context.json with structured failure data for regression test fixtures."""
        data = {
            "ticket_key": ticket_key,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "stage": stage,
            "outcome": outcome,
            "error_type": error_type,
            "error_message": error_message,
            "context": context or {},
        }
        dir_path = self._ticket_dir(ticket_key)
        file_path = os.path.join(dir_path, "failure-context.json")
        with open(file_path, "w") as f:
            json.dump(data, f, indent=2)
        return file_path
