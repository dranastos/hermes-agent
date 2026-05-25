from __future__ import annotations

"""Persistence helpers for the skill-health subsystem."""

import json
import sqlite3
import time
import uuid
from typing import Any, Dict, Iterable, List, Optional

from hermes_state import SessionDB

from .models import (
    CANDIDATE_STATUS_OPEN,
    SkillFeedback,
    SkillHealthSnapshot,
    SkillPatchCandidate,
    WorkflowEvent,
    WorkflowRun,
)


class SkillHealthStorage:
    """Thin persistence wrapper around the shared Hermes SessionDB."""

    def __init__(self, session_db: SessionDB | None = None):
        self.session_db = session_db or SessionDB()

    @property
    def _conn(self) -> sqlite3.Connection:
        return self.session_db._conn

    def _execute_write(self, fn):
        return self.session_db._execute_write(fn)

    @staticmethod
    def _json_dumps_safe(value: Any, fallback: str) -> str:
        if value is None:
            return fallback
        try:
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        except TypeError:
            return json.dumps({"repr": repr(value)}, ensure_ascii=False, sort_keys=True)

    @staticmethod
    def _now_ts() -> float:
        return time.time()

    @staticmethod
    def _row_to_workflow_run(row: sqlite3.Row | None) -> WorkflowRun | None:
        if row is None:
            return None
        return WorkflowRun(**dict(row))

    @staticmethod
    def _row_to_workflow_event(row: sqlite3.Row | None) -> WorkflowEvent | None:
        if row is None:
            return None
        return WorkflowEvent(**dict(row))

    @staticmethod
    def _row_to_skill_feedback(row: sqlite3.Row | None) -> SkillFeedback | None:
        if row is None:
            return None
        return SkillFeedback(**dict(row))

    @staticmethod
    def _row_to_patch_candidate(row: sqlite3.Row | None) -> SkillPatchCandidate | None:
        if row is None:
            return None
        return SkillPatchCandidate(**dict(row))

    @staticmethod
    def _row_to_snapshot(row: sqlite3.Row | None) -> SkillHealthSnapshot | None:
        if row is None:
            return None
        return SkillHealthSnapshot(**dict(row))

    def create_workflow_run(
        self,
        *,
        session_id: str,
        source: str,
        primary_skill_name: str | None = None,
        toolsets: List[str] | None = None,
        parent_run_id: str | None = None,
        metadata: Dict[str, Any] | None = None,
        started_at: float | None = None,
    ) -> str:
        run_id = uuid.uuid4().hex
        started_at = started_at if started_at is not None else self._now_ts()
        toolsets_json = self._json_dumps_safe(toolsets or [], "[]")
        metadata_json = self._json_dumps_safe(metadata or {}, "{}")

        def _write(conn: sqlite3.Connection) -> str:
            conn.execute(
                """
                INSERT INTO workflow_runs (
                    id, session_id, parent_run_id, source, primary_skill_name,
                    toolsets_json, started_at, finished_at, outcome, retry_count,
                    user_corrected, followup_needed, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, 0, 0, 0, ?)
                """,
                (
                    run_id,
                    session_id,
                    parent_run_id,
                    source,
                    primary_skill_name,
                    toolsets_json,
                    started_at,
                    "unknown",
                    metadata_json,
                ),
            )
            return run_id

        return self._execute_write(_write)

    def finish_workflow_run(
        self,
        run_id: str,
        *,
        outcome: str,
        retry_count: int = 0,
        followup_needed: bool = False,
        metadata: Dict[str, Any] | None = None,
        finished_at: float | None = None,
    ) -> None:
        finished_at = finished_at if finished_at is not None else self._now_ts()
        metadata_json = self._json_dumps_safe(metadata or {}, "{}")

        def _write(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                UPDATE workflow_runs
                   SET finished_at = ?,
                       outcome = ?,
                       retry_count = ?,
                       followup_needed = ?,
                       metadata_json = CASE
                           WHEN COALESCE(?, '{}') = '{}' THEN metadata_json
                           ELSE ?
                       END
                 WHERE id = ?
                """,
                (
                    finished_at,
                    outcome,
                    retry_count,
                    1 if followup_needed else 0,
                    metadata_json,
                    metadata_json,
                    run_id,
                ),
            )

        self._execute_write(_write)

    def append_workflow_event(
        self,
        *,
        run_id: str,
        event_type: str,
        payload: Dict[str, Any] | None = None,
        created_at: float | None = None,
    ) -> int:
        created_at = created_at if created_at is not None else self._now_ts()
        payload_json = self._json_dumps_safe(payload or {}, "{}")

        def _write(conn: sqlite3.Connection) -> int:
            cur = conn.execute(
                """
                INSERT INTO workflow_events (run_id, event_type, created_at, payload_json)
                VALUES (?, ?, ?, ?)
                """,
                (run_id, event_type, created_at, payload_json),
            )
            return int(cur.lastrowid)

        return self._execute_write(_write)

    def record_skill_feedback(
        self,
        *,
        run_id: str,
        skill_name: str | None,
        feedback_type: str,
        excerpt: str,
        metadata: Dict[str, Any] | None = None,
        created_at: float | None = None,
    ) -> int:
        created_at = created_at if created_at is not None else self._now_ts()
        metadata_json = self._json_dumps_safe(metadata or {}, "{}")

        def _write(conn: sqlite3.Connection) -> int:
            cur = conn.execute(
                """
                INSERT INTO skill_feedback (
                    run_id, skill_name, feedback_type, excerpt, created_at, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, skill_name, feedback_type, excerpt, created_at, metadata_json),
            )
            return int(cur.lastrowid)

        return self._execute_write(_write)

    def create_patch_candidate(
        self,
        *,
        skill_name: str,
        severity: str,
        reason: str,
        evidence: Dict[str, Any] | None = None,
        status: str = CANDIDATE_STATUS_OPEN,
        created_at: float | None = None,
    ) -> int:
        created_at = created_at if created_at is not None else self._now_ts()
        evidence_json = self._json_dumps_safe(evidence or {}, "{}")

        def _write(conn: sqlite3.Connection) -> int:
            cur = conn.execute(
                """
                INSERT INTO skill_patch_candidates (
                    skill_name, status, severity, reason, evidence_json,
                    created_at, updated_at, resolved_at, resolution_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL)
                """,
                (
                    skill_name,
                    status,
                    severity,
                    reason,
                    evidence_json,
                    created_at,
                    created_at,
                ),
            )
            return int(cur.lastrowid)

        return self._execute_write(_write)

    def list_open_patch_candidates(
        self,
        skill_name: str | None = None,
    ) -> List[SkillPatchCandidate]:
        sql = """
            SELECT *
              FROM skill_patch_candidates
             WHERE status = ?
        """
        params: list[Any] = [CANDIDATE_STATUS_OPEN]
        if skill_name:
            sql += " AND skill_name = ?"
            params.append(skill_name)
        sql += " ORDER BY updated_at DESC, id DESC"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_patch_candidate(row) for row in rows if row is not None]

    def resolve_patch_candidate(
        self,
        candidate_id: int,
        *,
        status: str,
        resolution_notes: str | None = None,
        resolved_at: float | None = None,
    ) -> None:
        resolved_at = resolved_at if resolved_at is not None else self._now_ts()

        def _write(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                UPDATE skill_patch_candidates
                   SET status = ?,
                       updated_at = ?,
                       resolved_at = ?,
                       resolution_notes = ?
                 WHERE id = ?
                """,
                (status, resolved_at, resolved_at, resolution_notes, candidate_id),
            )

        self._execute_write(_write)

    def write_skill_health_snapshot(
        self,
        *,
        skill_name: str,
        computed_at: float,
        run_count_7d: int,
        run_count_30d: int,
        success_rate_7d: float,
        success_rate_30d: float,
        correction_rate_30d: float,
        retry_avg_30d: float,
        last_used_at: float | None,
        last_patched_at: float | None,
        trend: str,
        is_stale: bool,
        metadata: Dict[str, Any] | None = None,
    ) -> int:
        metadata_json = self._json_dumps_safe(metadata or {}, "{}")

        def _write(conn: sqlite3.Connection) -> int:
            cur = conn.execute(
                """
                INSERT INTO skill_health_snapshots (
                    skill_name, computed_at, run_count_7d, run_count_30d,
                    success_rate_7d, success_rate_30d, correction_rate_30d,
                    retry_avg_30d, last_used_at, last_patched_at, trend,
                    is_stale, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    skill_name,
                    computed_at,
                    run_count_7d,
                    run_count_30d,
                    success_rate_7d,
                    success_rate_30d,
                    correction_rate_30d,
                    retry_avg_30d,
                    last_used_at,
                    last_patched_at,
                    trend,
                    1 if is_stale else 0,
                    metadata_json,
                ),
            )
            return int(cur.lastrowid)

        return self._execute_write(_write)

    def get_recent_workflow_runs(self, *, limit: int = 20) -> List[WorkflowRun]:
        rows = self._conn.execute(
            "SELECT * FROM workflow_runs ORDER BY started_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [self._row_to_workflow_run(row) for row in rows if row is not None]

    def get_workflow_run(self, run_id: str) -> WorkflowRun | None:
        row = self._conn.execute(
            "SELECT * FROM workflow_runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        return self._row_to_workflow_run(row)

    def get_runs_for_skill(self, skill_name: str, *, since_days: int | None = None) -> List[WorkflowRun]:
        sql = "SELECT * FROM workflow_runs WHERE primary_skill_name = ?"
        params: list[Any] = [skill_name]
        if since_days is not None:
            sql += " AND started_at >= ?"
            params.append(self._now_ts() - (since_days * 86400))
        sql += " ORDER BY started_at DESC, id DESC"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_workflow_run(row) for row in rows if row is not None]

    def get_feedback_for_skill(
        self,
        skill_name: str,
        *,
        since_days: int | None = None,
    ) -> List[SkillFeedback]:
        sql = "SELECT * FROM skill_feedback WHERE skill_name = ?"
        params: list[Any] = [skill_name]
        if since_days is not None:
            sql += " AND created_at >= ?"
            params.append(self._now_ts() - (since_days * 86400))
        sql += " ORDER BY created_at DESC, id DESC"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_skill_feedback(row) for row in rows if row is not None]

    def get_latest_snapshot(self, skill_name: str) -> SkillHealthSnapshot | None:
        row = self._conn.execute(
            """
            SELECT *
              FROM skill_health_snapshots
             WHERE skill_name = ?
             ORDER BY computed_at DESC, id DESC
             LIMIT 1
            """,
            (skill_name,),
        ).fetchone()
        return self._row_to_snapshot(row)

    def list_snapshots(self, skill_name: str | None = None, *, limit: int = 100) -> List[SkillHealthSnapshot]:
        sql = "SELECT * FROM skill_health_snapshots"
        params: list[Any] = []
        if skill_name:
            sql += " WHERE skill_name = ?"
            params.append(skill_name)
        sql += " ORDER BY computed_at DESC, id DESC LIMIT ?"
        params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_snapshot(row) for row in rows if row is not None]

    def find_recent_run_for_session(
        self,
        session_id: str,
        *,
        before_started_at: float | None = None,
        exclude_run_id: str | None = None,
        finished_only: bool = False,
    ) -> WorkflowRun | None:
        sql = "SELECT * FROM workflow_runs WHERE session_id = ?"
        params: list[Any] = [session_id]
        if exclude_run_id:
            sql += " AND id != ?"
            params.append(exclude_run_id)
        if before_started_at is not None:
            sql += " AND started_at <= ?"
            params.append(before_started_at)
        if finished_only:
            sql += " AND finished_at IS NOT NULL"
        sql += " ORDER BY started_at DESC, id DESC LIMIT 1"
        row = self._conn.execute(sql, params).fetchone()
        return self._row_to_workflow_run(row)

    def mark_run_user_corrected(self, run_id: str, *, corrected: bool = True) -> None:
        def _write(conn: sqlite3.Connection) -> None:
            conn.execute(
                "UPDATE workflow_runs SET user_corrected = ? WHERE id = ?",
                (1 if corrected else 0, run_id),
            )

        self._execute_write(_write)

    def list_skills_with_runs(self, *, limit: int = 200) -> List[str]:
        rows = self._conn.execute(
            """
            SELECT DISTINCT primary_skill_name
              FROM workflow_runs
             WHERE primary_skill_name IS NOT NULL AND primary_skill_name != ''
             ORDER BY primary_skill_name ASC
             LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [row[0] for row in rows if row and row[0]]

    def list_workflow_events(self, run_id: str) -> List[WorkflowEvent]:
        rows = self._conn.execute(
            "SELECT * FROM workflow_events WHERE run_id = ? ORDER BY created_at ASC, id ASC",
            (run_id,),
        ).fetchall()
        return [self._row_to_workflow_event(row) for row in rows if row is not None]
