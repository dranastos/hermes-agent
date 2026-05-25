from __future__ import annotations

"""Runtime logging adapter for the skill-health subsystem."""

import os
import time
from typing import Any, Dict, Iterable, Optional

from hermes_cli.config import cfg_get

from .models import (
    EVENT_SKILL_LOADED,
    EVENT_WORKFLOW_FAILED,
    EVENT_WORKFLOW_FINISHED,
    EVENT_WORKFLOW_RETRIED,
    EVENT_WORKFLOW_STARTED,
    RUN_OUTCOME_FAILURE,
    RUN_OUTCOME_SUCCESS,
)
from .storage import SkillHealthStorage


class SkillHealthLogger:
    """Small runtime-facing facade over skill-health persistence.

    The logger is intentionally tolerant: when disabled or when storage fails,
    it degrades to a no-op so the main agent loop stays unaffected.
    """

    def __init__(
        self,
        *,
        storage: SkillHealthStorage | None,
        enabled: bool,
        session_id: str,
        source: str,
        parent_run_id: str | None = None,
        toolsets: Iterable[str] | None = None,
        metadata: Dict[str, Any] | None = None,
    ):
        self.storage = storage
        self.enabled = bool(enabled and storage is not None)
        self.session_id = session_id
        self.source = source
        self.parent_run_id = parent_run_id
        self.toolsets = list(toolsets or [])
        self.metadata = dict(metadata or {})
        self.run_id: str | None = None
        self.retry_count = 0
        self.primary_skill_name: str | None = None
        self._finished = False

    @classmethod
    def from_config(
        cls,
        *,
        config: dict | None,
        session_db,
        session_id: str,
        platform: str | None,
        parent_session_id: str | None,
        toolsets: Iterable[str] | None,
        provider: str | None,
        model: str | None,
    ) -> "SkillHealthLogger":
        config = config or {}
        enabled = bool(cfg_get(config, "skill_health", "enabled", default=True))
        storage = None
        if enabled and session_db is not None:
            storage = SkillHealthStorage(session_db=session_db)
        source = cls._normalize_source(platform=platform, parent_session_id=parent_session_id)
        metadata = {
            "platform": platform or "",
            "provider": provider or "",
            "model": model or "",
        }
        return cls(
            storage=storage,
            enabled=enabled,
            session_id=session_id,
            source=source,
            parent_run_id=None,
            toolsets=toolsets,
            metadata=metadata,
        )

    @staticmethod
    def _normalize_source(*, platform: str | None, parent_session_id: str | None) -> str:
        raw = (os.environ.get("HERMES_SESSION_SOURCE") or "").strip().lower()
        if raw in {"cron", "delegation", "cli", "gateway"}:
            return raw
        if raw in {"telegram", "discord", "slack", "whatsapp", "signal", "matrix", "feishu", "dingtalk", "api", "tui"}:
            return "gateway"
        if parent_session_id:
            return "delegation"
        if platform and platform not in {"", "cli"}:
            return "gateway"
        return "cli"

    def start_run(self, *, primary_skill_name: str | None = None, metadata: Dict[str, Any] | None = None) -> str | None:
        if not self.enabled or self.run_id is not None:
            return self.run_id
        self.primary_skill_name = primary_skill_name or self.primary_skill_name
        merged_metadata = dict(self.metadata)
        if metadata:
            merged_metadata.update(metadata)
        try:
            self.run_id = self.storage.create_workflow_run(
                session_id=self.session_id,
                source=self.source,
                primary_skill_name=self.primary_skill_name,
                toolsets=list(self.toolsets),
                parent_run_id=self.parent_run_id,
                metadata=merged_metadata,
            )
            self.log_event(EVENT_WORKFLOW_STARTED, payload=merged_metadata)
            return self.run_id
        except Exception:
            self.enabled = False
            return None

    def finish_run(
        self,
        *,
        outcome: str,
        followup_needed: bool = False,
        metadata: Dict[str, Any] | None = None,
    ) -> None:
        if not self.enabled or not self.run_id or self._finished:
            return
        try:
            if self.primary_skill_name:
                self.storage._execute_write(
                    lambda conn: conn.execute(
                        "UPDATE workflow_runs SET primary_skill_name = ? WHERE id = ?",
                        (self.primary_skill_name, self.run_id),
                    )
                )
            self.storage.finish_workflow_run(
                self.run_id,
                outcome=outcome,
                retry_count=self.retry_count,
                followup_needed=followup_needed,
                metadata=metadata,
            )
            event_type = EVENT_WORKFLOW_FAILED if outcome == RUN_OUTCOME_FAILURE else EVENT_WORKFLOW_FINISHED
            self.log_event(event_type, payload={"outcome": outcome, **(metadata or {})})
            self._finished = True
        except Exception:
            self.enabled = False

    def log_event(self, event_type: str, *, payload: Dict[str, Any] | None = None) -> int | None:
        if not self.enabled or not self.run_id:
            return None
        try:
            return self.storage.append_workflow_event(
                run_id=self.run_id,
                event_type=event_type,
                payload=payload or {},
            )
        except Exception:
            self.enabled = False
            return None

    def mark_retry(self, *, reason: str | None = None, payload: Dict[str, Any] | None = None) -> None:
        if not self.enabled:
            return
        self.retry_count += 1
        merged = dict(payload or {})
        if reason:
            merged["reason"] = reason
        merged["retry_count"] = self.retry_count
        self.log_event(EVENT_WORKFLOW_RETRIED, payload=merged)

    def set_primary_skill(self, skill_name: str | None) -> None:
        if not skill_name:
            return
        if self.primary_skill_name == skill_name:
            return
        self.primary_skill_name = skill_name
        if not self.enabled or not self.run_id:
            return
        try:
            self.storage._execute_write(
                lambda conn: conn.execute(
                    "UPDATE workflow_runs SET primary_skill_name = COALESCE(primary_skill_name, ?) WHERE id = ?",
                    (skill_name, self.run_id),
                )
            )
        except Exception:
            self.enabled = False

    def log_skill_loaded(self, skill_name: str | None, *, payload: Dict[str, Any] | None = None) -> None:
        if not skill_name:
            return
        event_payload = {"skill_name": skill_name}
        if payload:
            event_payload.update(payload)
        self.log_event(EVENT_SKILL_LOADED, payload=event_payload)
        self.set_primary_skill(skill_name)

    def finish_success(self, *, metadata: Dict[str, Any] | None = None) -> None:
        self.finish_run(outcome=RUN_OUTCOME_SUCCESS, metadata=metadata)
