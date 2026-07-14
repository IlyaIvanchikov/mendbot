# pipeline/orchestrator.py
from __future__ import annotations

import logging
import os
import time

from config import AppConfig, SecondaryReviewConfig, extract_fix_version_number, load_branches_config, load_pricing, load_repos_config, resolve_base_branch, resolve_pr_target
from pipeline.formatters import format_metrics_report, format_metrics_slack
from pipeline.metrics import PipelineMetrics
from pipeline import outcomes
from pipeline.ui import PipelineUI, Stage
from services import sentry as sentry_service
from services.agent import AgentClient, run_git_sync
from services.review.report import format_review_report
from services.review.reviewer import Reviewer, run_review
from services.models import MODELS
from services.prompt_builders import (
    _extract_sections,
    build_diagnosis_prompt,
    build_fix_prompt,
    parse_affected_repos,
    parse_diagnosis_output,
)
from services.verification import verify_fix
from services.git import create_worktree, remove_worktree, push_branch, create_pr, delete_remote_branch, update_pr_body
from services.jira import JiraTicket, generate_branch_name
from services.reports import ReportManager
from services.repo_resolver import resolve_repo
from slack.interactions import parse_repo_selection, parse_branch_selection
from slack.messages import (
    format_short_diagnostic,
    format_pr_created,
    format_pr_created_multi,
    format_skipped,
    format_error,
    format_not_backend,
    format_ask_repo,
    format_ask_fix_version,
)

logger = logging.getLogger(__name__)


class Orchestrator:
    """Main pipeline controller -- channel-agnostic, uses PipelineUI for all interaction."""
    def __init__(
        self,
        config: AppConfig,
        repos_config: dict,
        branches_config: dict,
    ):
        self.config = config
        self.repos_config = repos_config
        self.branches_config = branches_config
        self.reports = ReportManager()
        self.pricing = load_pricing()
        self.agent = AgentClient()
        self.secondary_review = SecondaryReviewConfig.from_env()
        self.reviewers = [Reviewer(agent=self.agent, model=MODELS.review)]
        if self.secondary_review.enabled and self.secondary_review.model:
            self.reviewers.append(
                Reviewer(
                    agent=AgentClient(base_url=self.secondary_review.base_url),
                    model=self.secondary_review.model,
                )
            )

    @classmethod
    def from_config(cls, config: AppConfig) -> Orchestrator:
        """Build an Orchestrator with repo/branch configs loaded from disk — one call per channel."""
        return cls(
            config=config,
            repos_config=load_repos_config(),
            branches_config=load_branches_config(),
        )

    def run_pipeline(self, ticket: JiraTicket, ui: PipelineUI) -> str:
        """Run the full pipeline with any UI adapter."""
        if not ticket.is_backend:
            ui.show_message(format_not_backend(ticket.key))
            ui.show_result(outcomes.SKIPPED_NOT_BACKEND, None)
            return outcomes.SKIPPED_NOT_BACKEND

        try:
            return self._execute_pipeline(ticket, ui)
        except Exception as e:
            logger.exception(f"Pipeline failed for {ticket.key}")
            ui.show_message(format_error("pipeline", str(e)))
            ui.show_result(outcomes.ERROR, None)
            self.reports.save_result(ticket_key=ticket.key, outcome=outcomes.ERROR, error_message=str(e))
            self.reports.save_failure_context(
                ticket_key=ticket.key,
                stage="pipeline",
                outcome=outcomes.ERROR,
                error_type=type(e).__name__,
                error_message=str(e),
            )
            return outcomes.ERROR

    def _timed_stage(self, stage: Stage, ui: PipelineUI, metrics: PipelineMetrics):
        """Context manager: call on_stage_start/end and record timing."""
        class _StageCtx:
            def __enter__(ctx):
                ctx.t0 = time.monotonic()
                ui.on_stage_start(stage)
                return ctx
            def __exit__(ctx, *exc):
                duration = time.monotonic() - ctx.t0
                metrics.stage_timings[stage.value] = duration
                ui.on_stage_end(stage, duration)
                return False
        return _StageCtx()

    def _execute_pipeline(self, ticket: JiraTicket, ui: PipelineUI) -> str:
        metrics = PipelineMetrics()
        metrics.started_at = time.monotonic()

        # Resolve repo
        with self._timed_stage(Stage.RESOLVE_REPO, ui, metrics):
            sentry_project = ticket.sentry_info["project_name"] if ticket.sentry_info else None
            repo_name = resolve_repo(
                self.repos_config, sentry_project, ticket.summary, ticket.description,
            )
        if repo_name is None:
            # Prompt outside the timed stage — human think-time must not pollute stage metrics.
            # Dedupe: many Sentry slugs map to the same monorepo.
            available = sorted({info["repo"] for info in self.repos_config.values()})
            reply_text = ui.ask_choice(format_ask_repo(ticket.key), available)
            repo_name = parse_repo_selection(reply_text, available)
            if repo_name is None:
                ui.show_message("Unknown repo. Cancelling.")
                ui.show_result(outcomes.ERROR, None)
                return outcomes.ERROR

        repo_path = os.path.join(self.config.repos_base_path, repo_name)

        # Resolve fix version (from ticket or by asking) — prompt outside the timed stage
        version_num: str | None = None
        if ticket.fix_version:
            version_num = extract_fix_version_number(ticket.fix_version)
        if version_num is None:
            available_versions = sorted((self.branches_config.get("default") or {}).keys())
            reply_text = ui.ask_choice(format_ask_fix_version(ticket.key), available_versions)
            version_num = parse_branch_selection(reply_text)

        # Derive primary repo branch
        with self._timed_stage(Stage.RESOLVE_BRANCH, ui, metrics):
            base_branch = resolve_base_branch(self.branches_config, repo_name, version_num)
            if base_branch is None:
                raise RuntimeError(
                    f"No branch configured for repo {repo_name!r} at fix version {version_num!r}. "
                    f"Add it to config/branches.yaml."
                )
            # PR target is decoupled from the branch base: we cut the fix branch
            # from `base_branch` but always open the PR against `pr_target`.
            pr_target = resolve_pr_target(self.branches_config)

        self.reports.save_ticket_info(
            ticket_key=ticket.key,
            summary=ticket.summary,
            repo_name=repo_name,
            base_branch=base_branch,
            fix_version=ticket.fix_version,
            sentry_url=ticket.sentry_info["url"] if ticket.sentry_info else None,
            attachments=ticket.attachments,
            skipped_attachments=ticket.skipped_attachments,
        )

        # Fetch Sentry
        sentry_context_text = ""
        with self._timed_stage(Stage.SENTRY_FETCH, ui, metrics):
            if ticket.sentry_info:
                try:
                    sentry_issue = sentry_service.fetch_issue_sync(
                        issue_id=ticket.sentry_info["issue_id"],
                        sentry_base_url=self.config.sentry_base_url,
                        sentry_auth_token=self.config.sentry_auth_token,
                        sentry_org=self.config.sentry_org,
                        project_slug=ticket.sentry_info.get("project_slug", ""),
                    )
                    sentry_context_text = sentry_service.format_sentry_context(sentry_issue)
                except Exception as e:
                    logger.warning(f"Failed to fetch Sentry issue: {e}")
                    sentry_context_text = f"(Sentry fetch failed: {e})"
                if sentry_context_text and not sentry_context_text.startswith("(Sentry fetch failed"):
                    self.reports.save_sentry_context(ticket.key, sentry_context_text)

        # Diagnose
        with self._timed_stage(Stage.DIAGNOSIS, ui, metrics):
            diagnosis_prompt = build_diagnosis_prompt(
                error_title=ticket.summary,
                sentry_context=sentry_context_text,
                jira_description=ticket.description,
                repo_name=repo_name,
                docs_path=self.config.docs_path,
                jira_comments=ticket.comments,
                attachment_paths=[a.path for a in ticket.attachments],
            )
            diagnosis_result = self.agent.run(
                prompt=diagnosis_prompt,
                working_dir=repo_path,
                timeout=1200.0,
                role="diagnosis",
                model=MODELS.opus,
            )
            diagnosis_text = parse_diagnosis_output(diagnosis_result.text)
            metrics.token_usage["diagnosis"] = diagnosis_result.token_usage
            if diagnosis_result.model:
                metrics.model = diagnosis_result.model

        self.reports.save_diagnosis(ticket_key=ticket.key, diagnosis_text=diagnosis_text)

        # Approval
        sections = _extract_sections(diagnosis_text)
        root_cause_text = sections.get("Root Cause", "See attached report")
        risk_text = sections.get("Risk", "Unknown")
        summary_msg = format_short_diagnostic(
            ticket_key=ticket.key,
            repo_name=repo_name,
            base_branch=base_branch,
            root_cause=root_cause_text,
            risk_text=risk_text,
        )

        with self._timed_stage(Stage.APPROVAL, ui, metrics):
            decision = ui.ask_approval(
                summary_msg,
                self.reports.get_diagnosis_path(ticket.key),
            )

        if decision != "fix":
            ui.show_message(format_skipped())
            ui.show_result(outcomes.SKIPPED, None)
            self.reports.save_result(ticket_key=ticket.key, outcome=outcomes.SKIPPED)
            return outcomes.SKIPPED

        # Parse affected repos
        affected_repos = parse_affected_repos(
            diagnosis_text, repo_name, self.repos_config,
        )
        # Filter to repos that exist locally
        affected_repos = [
            r for r in affected_repos
            if os.path.isdir(os.path.join(self.config.repos_base_path, r))
        ]
        if not affected_repos:
            affected_repos = [repo_name]

        is_multi_repo = len(affected_repos) > 1
        base_branch_name = generate_branch_name(ticket.key, ticket.summary)

        # Fix each affected repo
        fix_results: list[dict] = []

        for fix_repo in affected_repos:
            fix_repo_path = os.path.join(self.config.repos_base_path, fix_repo)
            fix_branch = f"{base_branch_name}--{fix_repo}" if is_multi_repo else base_branch_name
            worktree_path = None

            # Resolve base branch per repo from the chosen fix version
            fix_base_branch = base_branch
            if fix_repo != repo_name:
                resolved = resolve_base_branch(self.branches_config, fix_repo, version_num)
                if resolved:
                       fix_base_branch = resolved
                else:
                    reply_text = ui.ask_choice(
                        f"*{ticket.key}*: no base branch configured for `{fix_repo}` "
                        f"at fix version `{version_num}`. Which branch should the fix "
                        f"be based on?",
                        ["develop", "stage"],
                    )
                    fix_base_branch = parse_branch_selection(reply_text)

            try:
                worktree_path = create_worktree(fix_repo_path, fix_base_branch, fix_branch)

                with self._timed_stage(Stage.FIX, ui, metrics):
                    fix_prompt = build_fix_prompt(diagnosis_text, fix_repo)
                    fix_result = self.agent.run(
                        prompt=fix_prompt, working_dir=worktree_path, timeout=900.0,
                        role="fix",
                        model=MODELS.opus,
                    )
                    metrics.token_usage[f"fix:{fix_repo}" if is_multi_repo else "fix"] = fix_result.token_usage
                    if fix_result.model and not metrics.model:
                        metrics.model = fix_result.model

                # Commit Claude's raw fix before verification so lint:fix
                # reformats on top rather than reverting the fix entirely.
                run_git_sync(["git", "add", "-A"], cwd=worktree_path)
                run_git_sync(
                    ["git", "commit", "--no-verify", "-m",
                     f"fix({ticket.key}): auto-fix from pipeline\n\n{ticket.summary}"],
                    cwd=worktree_path,
                )

                with self._timed_stage(Stage.VERIFICATION, ui, metrics):
                    verification = verify_fix(worktree_path, agent=self.agent)

                fix_results.append({
                    "repo": fix_repo, "repo_path": fix_repo_path,
                    "worktree": worktree_path, "branch": fix_branch,
                    "base_branch": fix_base_branch, "verification": verification,
                    "ok": True,
                })

            except Exception as e:
                logger.error(f"Fix failed for {fix_repo}: {e}")
                fix_results.append({
                    "repo": fix_repo, "repo_path": fix_repo_path,
                    "worktree": worktree_path, "branch": fix_branch,
                    "base_branch": fix_base_branch, "verification": {},
                    "ok": False, "error": str(e),
                })

        # All-or-nothing gate
        all_ok = all(r["ok"] for r in fix_results)

        if not all_ok:
            for r in fix_results:
                if r["worktree"] is None:
                    continue
                try:
                    remove_worktree(r["repo_path"], r["worktree"], r["branch"])
                except Exception:
                    pass
            failed = [r for r in fix_results if not r["ok"]]
            error_msg = "; ".join(f"{r['repo']}: {r.get('error', 'unknown')}" for r in failed)
            ui.show_message(format_error("fix", f"Multi-repo fix failed: {error_msg}"))
            ui.show_result(outcomes.ERROR, None)
            self.reports.save_result(
                ticket_key=ticket.key, outcome="multi_repo_partial_failure",
                error_message=error_msg,
            )
            self.reports.save_failure_context(
                ticket_key=ticket.key,
                stage="fix",
                outcome="multi_repo_partial_failure",
                error_type="MultiRepoPartialFailure",
                error_message=error_msg,
                context={
                    "primary_repo": repo_name,
                    "affected_repos": affected_repos,
                    "base_branch": base_branch,
                    "failed_repos": [r["repo"] for r in failed],
                },
            )
            self._save_and_show_metrics(ticket.key, metrics, ui)
            return outcomes.ERROR

        # Review — upload to Slack, not PR
        with self._timed_stage(Stage.REVIEW, ui, metrics):
            for r in fix_results:
                if not r["ok"]:
                    continue
                _, diff_out, _ = run_git_sync(
                    ["git", "diff", f"origin/{r['base_branch']}..HEAD"],
                    cwd=r["worktree"],
                )
                if diff_out.strip():
                    try:
                        review_result = run_review(
                            diff=diff_out,
                            diagnosis=diagnosis_text,
                            working_dir=r["worktree"],
                            reviewers=self.reviewers,
                        )
                        review_report = format_review_report(review_result)
                        self.reports.save_review(ticket.key, review_report)
                        ui.upload_file(
                            self.reports.get_review_path(ticket.key),
                            f"{ticket.key} — Review",
                        )
                    except Exception as e:
                        logger.warning(f"Review failed: {e}")

        # Commit, push, and create PRs
        with self._timed_stage(Stage.GIT_PR, ui, metrics):
            pr_urls: list[dict] = []
            pushed_branches: list[dict] = []

            try:
                for r in fix_results:
                    # Stage and commit lint/format changes on top of Claude's fix (if any)
                    run_git_sync(["git", "add", "-A"], cwd=r["worktree"])
                    rc, _, _ = run_git_sync(["git", "diff", "--cached", "--quiet"], cwd=r["worktree"])
                    if rc != 0:  # there are lint/format changes
                        run_git_sync(
                            ["git", "commit", "--no-verify", "-m",
                             f"style({ticket.key}): lint and format fixes"],
                            cwd=r["worktree"],
                        )

                    # Check if branch has any commits beyond base (Claude's fix + optional lint)
                    _, log_out, _ = run_git_sync(
                        ["git", "log", "--oneline", f"origin/{r['base_branch']}..HEAD"],
                        cwd=r["worktree"],
                    )
                    if log_out.strip():
                        push_branch(r["worktree"], r["branch"])
                        pushed_branches.append(r)

                for r in pushed_branches:
                    pr_body = (
                        f"## Auto-fix for [{ticket.key}]"
                        f"({self.config.jira_base_url}/browse/{ticket.key})\n\n"
                        f"### Diagnosis\n{diagnosis_text}\n\n"
                        f"---\nGenerated by ai-fix-bugs pipeline"
                    )

                    pr_url = create_pr(
                        repo_path=r["worktree"],
                        branch_name=r["branch"],
                        base_branch=pr_target,
                        title=f"{ticket.key}: {ticket.summary}",
                        body=pr_body,
                    )
                    pr_urls.append({"repo": r["repo"], "pr_url": pr_url, "branch": r["branch"], "base": pr_target})

            except Exception as e:
                # Rollback pushed branches
                for pb in pushed_branches:
                    try:
                        delete_remote_branch(pb["repo_path"], pb["branch"])
                    except Exception:
                        pass
                for r in fix_results:
                    try:
                        remove_worktree(r["repo_path"], r["worktree"], r["branch"])
                    except Exception:
                        pass
                raise

            # Cross-link PRs
            if len(pr_urls) > 1:
                for pr_info in pr_urls:
                    others = [p for p in pr_urls if p["pr_url"] != pr_info["pr_url"]]
                    related = "\n".join(f"- {p['repo']}: {p['pr_url']}" for p in others)
                    update_pr_body(
                        fix_results[0]["repo_path"], pr_info["pr_url"],
                        f"## Related PRs\n{related}",
                    )

            # Save reports
            all_verification = {}
            for r in fix_results:
                if is_multi_repo:
                    all_verification[r["repo"]] = r["verification"]
                else:
                    all_verification = r["verification"]

            self.reports.save_fix_summary(
                ticket_key=ticket.key, diagnosis_text=diagnosis_text,
                verification_results=all_verification,
            )

            if not pr_urls:
                ui.show_message(
                    f"Claude Code completed but made no file changes for {ticket.key}. "
                    f"The bug may require manual investigation.",
                )
                ui.show_result(outcomes.NO_CHANGES, None)
                self.reports.save_result(ticket_key=ticket.key, outcome=outcomes.NO_CHANGES)
                self._save_and_show_metrics(ticket.key, metrics, ui)
                return outcomes.NO_CHANGES

            if is_multi_repo:
                ui.show_message(format_pr_created_multi(pr_urls))
                all_urls = [p["pr_url"] for p in pr_urls]
                self.reports.save_result(
                    ticket_key=ticket.key, outcome=outcomes.FIXED, pr_url=all_urls,
                )
            else:
                ui.show_message(format_pr_created(pr_urls[0]["pr_url"], pr_urls[0]["branch"], pr_urls[0]["base"]))
                self.reports.save_result(
                    ticket_key=ticket.key, outcome=outcomes.FIXED,
                    pr_url=pr_urls[0]["pr_url"], branch_name=pr_urls[0]["branch"],
                    base_branch=pr_urls[0]["base"],
                )

        ui.upload_file(
            self.reports.get_fix_summary_path(ticket.key),
            f"{ticket.key} -- Fix Summary",
        )
        self._save_and_show_metrics(ticket.key, metrics, ui)

        # Cleanup worktrees
        with self._timed_stage(Stage.CLEANUP, ui, metrics):
            cleanup_reply = ui.ask_choice(
                f"Remove {len(fix_results)} worktree(s)?",
                ["yes", "no"],
                default="no",
            )
            if cleanup_reply.strip().lower() in ("yes", "y", "1"):
                for r in fix_results:
                    remove_worktree(r["repo_path"], r["worktree"], r["branch"])
                ui.show_message("All worktrees removed.")
            else:
                paths = ", ".join(f"`{r['worktree']}`" for r in fix_results)
                ui.show_message(f"Worktrees kept: {paths}")

        ui.show_result(outcomes.FIXED, pr_urls[0]["pr_url"] if pr_urls else None)
        return outcomes.FIXED

    def _save_and_show_metrics(
        self, ticket_key: str, metrics: PipelineMetrics, ui: PipelineUI,
    ) -> None:
        metrics.finished_at = time.monotonic()
        slack_text = format_metrics_slack(metrics, self.pricing)
        report_text = format_metrics_report(ticket_key, metrics, self.pricing)
        self.reports.save_metrics(ticket_key=ticket_key, metrics_text=report_text)
        ui.show_metrics(slack_text, report_text)
