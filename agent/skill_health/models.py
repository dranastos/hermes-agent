from __future__ import annotations

"""Typed models and constants for the skill-health subsystem."""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

RUN_OUTCOME_SUCCESS = "success"
RUN_OUTCOME_PARTIAL = "partial"
RUN_OUTCOME_FAILURE = "failure"
RUN_OUTCOME_UNKNOWN = "unknown"
RUN_OUTCOMES = {
    RUN_OUTCOME_SUCCESS,
    RUN_OUTCOME_PARTIAL,
    RUN_OUTCOME_FAILURE,
    RUN_OUTCOME_UNKNOWN,
}

RUN_SOURCE_CLI = "cli"
RUN_SOURCE_GATEWAY = "gateway"
RUN_SOURCE_CRON = "cron"
RUN_SOURCE_DELEGATION = "delegation"
RUN_SOURCES = {
    RUN_SOURCE_CLI,
    RUN_SOURCE_GATEWAY,
    RUN_SOURCE_CRON,
    RUN_SOURCE_DELEGATION,
}

CANDIDATE_STATUS_OPEN = "open"
CANDIDATE_STATUS_DISMISSED = "dismissed"
CANDIDATE_STATUS_PATCHED = "patched"
CANDIDATE_STATUSES = {
    CANDIDATE_STATUS_OPEN,
    CANDIDATE_STATUS_DISMISSED,
    CANDIDATE_STATUS_PATCHED,
}

EVENT_WORKFLOW_STARTED = "workflow_started"
EVENT_WORKFLOW_FINISHED = "workflow_finished"
EVENT_WORKFLOW_FAILED = "workflow_failed"
EVENT_WORKFLOW_RETRIED = "workflow_retried"
EVENT_SKILL_LOADED = "skill_loaded"
EVENT_USER_CORRECTED = "user_corrected"
EVENT_DELEGATION_CHILD_FINISHED = "delegation_child_finished"
EVENT_CRON_JOB_FINISHED = "cron_job_finished"
EVENT_SKILL_PATCHED = "skill_patched"
EVENT_TYPES = {
    EVENT_WORKFLOW_STARTED,
    EVENT_WORKFLOW_FINISHED,
    EVENT_WORKFLOW_FAILED,
    EVENT_WORKFLOW_RETRIED,
    EVENT_SKILL_LOADED,
    EVENT_USER_CORRECTED,
    EVENT_DELEGATION_CHILD_FINISHED,
    EVENT_CRON_JOB_FINISHED,
    EVENT_SKILL_PATCHED,
}


@dataclass(slots=True)
class WorkflowRun:
    id: str
    session_id: str
    source: str
    started_at: float
    parent_run_id: Optional[str] = None
    primary_skill_name: Optional[str] = None
    toolsets_json: str = "[]"
    finished_at: Optional[float] = None
    outcome: str = RUN_OUTCOME_UNKNOWN
    retry_count: int = 0
    user_corrected: int = 0
    followup_needed: int = 0
    metadata_json: str = "{}"


@dataclass(slots=True)
class WorkflowEvent:
    id: int
    run_id: str
    event_type: str
    created_at: float
    payload_json: str = "{}"


@dataclass(slots=True)
class SkillFeedback:
    id: int
    run_id: str
    skill_name: Optional[str]
    feedback_type: str
    excerpt: str
    created_at: float
    metadata_json: str = "{}"


@dataclass(slots=True)
class SkillPatchCandidate:
    id: int
    skill_name: str
    status: str
    severity: str
    reason: str
    evidence_json: str
    created_at: float
    updated_at: float
    resolved_at: Optional[float] = None
    resolution_notes: Optional[str] = None


@dataclass(slots=True)
class SkillHealthSnapshot:
    id: int
    skill_name: str
    computed_at: float
    run_count_7d: int = 0
    run_count_30d: int = 0
    success_rate_7d: float = 0.0
    success_rate_30d: float = 0.0
    correction_rate_30d: float = 0.0
    retry_avg_30d: float = 0.0
    last_used_at: Optional[float] = None
    last_patched_at: Optional[float] = None
    trend: str = "unknown"
    is_stale: int = 0
    metadata_json: str = "{}"


@dataclass(slots=True)
class SkillHealthConfig:
    enabled: bool = True
    retention_days: int = 180
    stale_after_days: int = 45
    min_runs_for_trend: int = 3
    correction_rate_warn: float = 0.20
    repeated_failure_threshold: int = 3
    proactive_suggestions: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)
