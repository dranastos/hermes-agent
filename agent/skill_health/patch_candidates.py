from __future__ import annotations

"""Patch-candidate generation and resolution for skill-health."""

import json
import time
from typing import Any, Dict

from hermes_cli.config import cfg_get

from .aggregator import compute_skill_health
from .models import CANDIDATE_STATUS_PATCHED, CANDIDATE_STATUS_OPEN
from .storage import SkillHealthStorage


def build_candidate_evidence(*, skill_name: str, snapshot, failures: int, corrections: int) -> Dict[str, Any]:
    return {
        "skill_name": skill_name,
        "run_count_30d": snapshot.run_count_30d,
        "success_rate_30d": snapshot.success_rate_30d,
        "correction_rate_30d": snapshot.correction_rate_30d,
        "retry_avg_30d": snapshot.retry_avg_30d,
        "trend": snapshot.trend,
        "failures_30d": failures,
        "corrections_30d": corrections,
    }


def dedupe_open_candidate(storage: SkillHealthStorage, *, skill_name: str, reason: str) -> bool:
    for candidate in storage.list_open_patch_candidates(skill_name):
        if candidate.reason == reason:
            return True
    return False


def generate_patch_candidates(storage: SkillHealthStorage, config: dict | None = None, *, now: float | None = None) -> list[int]:
    config = config or {}
    now = time.time() if now is None else now
    repeated_failure_threshold = int(cfg_get(config, "skill_health", "repeated_failure_threshold", default=3))
    correction_rate_warn = float(cfg_get(config, "skill_health", "correction_rate_warn", default=0.20))
    created: list[int] = []

    for skill_name in storage.list_skills_with_runs():
        snapshot = compute_skill_health(storage, skill_name, now=now, config=config, persist=False)
        runs_30d = [run for run in storage.get_runs_for_skill(skill_name) if float(run.started_at or 0) >= now - 30 * 86400]
        failures = sum(1 for run in runs_30d if run.outcome == "failure")
        corrections = len([f for f in storage.get_feedback_for_skill(skill_name) if float(f.created_at or 0) >= now - 30 * 86400])
        reason = None
        severity = "medium"
        if failures >= repeated_failure_threshold:
            reason = "Repeated failures"
            severity = "high"
        elif snapshot.correction_rate_30d >= correction_rate_warn:
            reason = "High correction rate"
            severity = "medium"
        elif snapshot.trend == "worsening":
            reason = "Worsening trend"
            severity = "medium"
        if not reason or dedupe_open_candidate(storage, skill_name=skill_name, reason=reason):
            continue
        created.append(
            storage.create_patch_candidate(
                skill_name=skill_name,
                severity=severity,
                reason=reason,
                evidence=build_candidate_evidence(
                    skill_name=skill_name,
                    snapshot=snapshot,
                    failures=failures,
                    corrections=corrections,
                ),
                created_at=now,
            )
        )
    return created


def resolve_candidates_for_skill_patch(
    storage: SkillHealthStorage,
    skill_name: str,
    *,
    patch_metadata: Dict[str, Any] | None = None,
    resolved_at: float | None = None,
) -> list[int]:
    resolved_at = time.time() if resolved_at is None else resolved_at
    notes = json.dumps(patch_metadata or {}, ensure_ascii=False, sort_keys=True) if patch_metadata else "patched"
    resolved: list[int] = []
    for candidate in storage.list_open_patch_candidates(skill_name):
        storage.resolve_patch_candidate(
            candidate.id,
            status=CANDIDATE_STATUS_PATCHED,
            resolution_notes=notes,
            resolved_at=resolved_at,
        )
        resolved.append(candidate.id)
    return resolved
