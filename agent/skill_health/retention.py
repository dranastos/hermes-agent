from __future__ import annotations

"""Retention and doctor checks for skill-health."""

import time
from typing import Any, Dict

from .aggregator import compute_all_skill_health
from .storage import SkillHealthStorage


def prune_skill_health_data(
    storage: SkillHealthStorage,
    retention_days: int,
    *,
    snapshot_retention_days: int | None = None,
    now: float | None = None,
) -> dict[str, int]:
    now = time.time() if now is None else now
    before_ts = now - (retention_days * 86400)
    snapshot_before = now - ((snapshot_retention_days or retention_days) * 86400)

    conn = storage._conn
    counts: dict[str, int] = {}

    def _write(db_conn):
        counts["workflow_events"] = db_conn.execute(
            "DELETE FROM workflow_events WHERE created_at < ? AND run_id NOT IN (SELECT id FROM workflow_runs WHERE finished_at IS NULL)",
            (before_ts,),
        ).rowcount
        counts["skill_feedback"] = db_conn.execute(
            "DELETE FROM skill_feedback WHERE created_at < ?",
            (before_ts,),
        ).rowcount
        counts["workflow_runs"] = db_conn.execute(
            "DELETE FROM workflow_runs WHERE started_at < ? AND finished_at IS NOT NULL",
            (before_ts,),
        ).rowcount
        counts["resolved_candidates"] = db_conn.execute(
            "DELETE FROM skill_patch_candidates WHERE status != 'open' AND updated_at < ?",
            (before_ts,),
        ).rowcount
        counts["old_snapshots"] = db_conn.execute(
            """
            DELETE FROM skill_health_snapshots
             WHERE computed_at < ?
               AND id NOT IN (
                    SELECT MAX(id) FROM skill_health_snapshots GROUP BY skill_name
               )
            """,
            (snapshot_before,),
        ).rowcount

    storage._execute_write(_write)
    return counts


def doctor_skill_health(storage: SkillHealthStorage | None, *, config: dict | None = None) -> dict[str, Any]:
    config = config or {}
    enabled = bool((config.get("skill_health") or {}).get("enabled", True))
    if storage is None:
        return {"enabled": enabled, "status": "unavailable", "issues": ["Session DB unavailable"]}
    issues: list[str] = []
    tables = {row[0] for row in storage._conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    required = {"workflow_runs", "workflow_events", "skill_feedback", "skill_patch_candidates", "skill_health_snapshots"}
    missing = sorted(required - tables)
    if missing:
        issues.append(f"Missing tables: {', '.join(missing)}")
    try:
        compute_all_skill_health(storage, config=config, persist=False)
    except Exception as exc:
        issues.append(f"Aggregation failed: {exc}")
    status = "ok" if enabled and not issues else ("disabled" if not enabled else "warn")
    return {"enabled": enabled, "status": status, "issues": issues}
