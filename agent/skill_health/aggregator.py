from __future__ import annotations

"""Aggregation helpers for skill-health metrics and snapshots."""

import json
import time
from dataclasses import asdict
from typing import Any, Dict

from hermes_cli.config import cfg_get

from .models import (
    RUN_OUTCOME_SUCCESS,
    SkillHealthSnapshot,
)
from .storage import SkillHealthStorage


def detect_stale_skill(*, last_used_at: float | None, stale_after_days: int, now: float | None = None) -> bool:
    if not last_used_at:
        return True
    now = time.time() if now is None else now
    return (now - float(last_used_at)) > (stale_after_days * 86400)


def compute_trend(*, success_rate_7d: float, success_rate_30d: float, correction_rate_30d: float, min_runs_for_trend: int, run_count_30d: int) -> str:
    if run_count_30d < min_runs_for_trend:
        return "unknown"
    if correction_rate_30d >= 0.35 or success_rate_7d + 0.20 < success_rate_30d:
        return "worsening"
    if success_rate_7d > success_rate_30d + 0.10:
        return "improving"
    return "stable"


def _snapshot_from_metrics(skill_name: str, metrics: Dict[str, Any]) -> SkillHealthSnapshot:
    return SkillHealthSnapshot(id=0, skill_name=skill_name, **metrics)


def compute_skill_health(
    storage: SkillHealthStorage,
    skill_name: str,
    *,
    now: float | None = None,
    config: dict | None = None,
    persist: bool = True,
) -> SkillHealthSnapshot:
    now = time.time() if now is None else now
    config = config or {}
    stale_after_days = int(cfg_get(config, "skill_health", "stale_after_days", default=45))
    min_runs_for_trend = int(cfg_get(config, "skill_health", "min_runs_for_trend", default=3))

    all_runs = storage.get_runs_for_skill(skill_name)
    runs_30d = [run for run in all_runs if float(run.started_at or 0) >= now - 30 * 86400]
    runs_7d = [run for run in runs_30d if float(run.started_at or 0) >= now - 7 * 86400]
    all_feedback = storage.get_feedback_for_skill(skill_name)
    feedback_30d = [item for item in all_feedback if float(item.created_at or 0) >= now - 30 * 86400]

    run_count_30d = len(runs_30d)
    run_count_7d = len(runs_7d)
    success_rate_30d = (
        sum(1 for run in runs_30d if run.outcome == RUN_OUTCOME_SUCCESS) / run_count_30d
        if run_count_30d
        else 0.0
    )
    success_rate_7d = (
        sum(1 for run in runs_7d if run.outcome == RUN_OUTCOME_SUCCESS) / run_count_7d
        if run_count_7d
        else 0.0
    )
    correction_rate_30d = (len(feedback_30d) / run_count_30d) if run_count_30d else 0.0
    retry_avg_30d = (
        sum(int(run.retry_count or 0) for run in runs_30d) / run_count_30d
        if run_count_30d
        else 0.0
    )
    last_used_at = all_runs[0].started_at if all_runs else None
    patch_events = [event for run in all_runs[:20] for event in storage.list_workflow_events(run.id) if event.event_type == "skill_patched"]
    last_patched_at = max((event.created_at for event in patch_events), default=None)
    trend = compute_trend(
        success_rate_7d=success_rate_7d,
        success_rate_30d=success_rate_30d,
        correction_rate_30d=correction_rate_30d,
        min_runs_for_trend=min_runs_for_trend,
        run_count_30d=run_count_30d,
    )
    is_stale = detect_stale_skill(last_used_at=last_used_at, stale_after_days=stale_after_days, now=now)
    metrics = {
        "computed_at": now,
        "run_count_7d": run_count_7d,
        "run_count_30d": run_count_30d,
        "success_rate_7d": round(success_rate_7d, 4),
        "success_rate_30d": round(success_rate_30d, 4),
        "correction_rate_30d": round(correction_rate_30d, 4),
        "retry_avg_30d": round(retry_avg_30d, 4),
        "last_used_at": last_used_at,
        "last_patched_at": last_patched_at,
        "trend": trend,
        "is_stale": 1 if is_stale else 0,
        "metadata_json": json.dumps({"feedback_count_30d": len(feedback_30d)}, sort_keys=True),
    }
    snapshot = _snapshot_from_metrics(skill_name, metrics)
    if persist:
        snapshot_id = storage.write_skill_health_snapshot(
            skill_name=skill_name,
            computed_at=snapshot.computed_at,
            run_count_7d=snapshot.run_count_7d,
            run_count_30d=snapshot.run_count_30d,
            success_rate_7d=snapshot.success_rate_7d,
            success_rate_30d=snapshot.success_rate_30d,
            correction_rate_30d=snapshot.correction_rate_30d,
            retry_avg_30d=snapshot.retry_avg_30d,
            last_used_at=snapshot.last_used_at,
            last_patched_at=snapshot.last_patched_at,
            trend=snapshot.trend,
            is_stale=bool(snapshot.is_stale),
            metadata=json.loads(snapshot.metadata_json),
        )
        snapshot.id = snapshot_id
    return snapshot


def compute_all_skill_health(
    storage: SkillHealthStorage,
    *,
    now: float | None = None,
    config: dict | None = None,
    persist: bool = True,
) -> dict[str, SkillHealthSnapshot]:
    snapshots: dict[str, SkillHealthSnapshot] = {}
    for skill_name in storage.list_skills_with_runs():
        snapshots[skill_name] = compute_skill_health(
            storage,
            skill_name,
            now=now,
            config=config,
            persist=persist,
        )
    return snapshots
