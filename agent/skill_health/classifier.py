from __future__ import annotations

"""Outcome classification for skill-health workflow runs."""

from typing import Any, Mapping

from .models import (
    RUN_OUTCOME_FAILURE,
    RUN_OUTCOME_PARTIAL,
    RUN_OUTCOME_SUCCESS,
    RUN_OUTCOME_UNKNOWN,
)


def classify_run_outcome(
    result: Mapping[str, Any] | None = None,
    *,
    error: Exception | None = None,
    tool_failure_count: int = 0,
    retry_count: int = 0,
    interrupted: bool | None = None,
) -> str:
    """Normalize runtime state into a stable workflow outcome."""
    if error is not None:
        return RUN_OUTCOME_FAILURE

    result = result or {}
    interrupted = bool(result.get("interrupted")) if interrupted is None else bool(interrupted)
    completed = bool(result.get("completed", False))
    partial = bool(result.get("partial", False))
    final_response = (result.get("final_response") or "").strip()
    exit_reason = str(result.get("turn_exit_reason") or "").strip().lower()

    if interrupted or partial:
        return RUN_OUTCOME_PARTIAL
    if exit_reason in {"error", "exception", "tool_failure"}:
        return RUN_OUTCOME_FAILURE
    if tool_failure_count > 0 and not final_response and not completed:
        return RUN_OUTCOME_FAILURE
    if completed and final_response:
        return RUN_OUTCOME_SUCCESS
    if completed and tool_failure_count == 0:
        return RUN_OUTCOME_SUCCESS
    if retry_count > 0 and final_response:
        return RUN_OUTCOME_PARTIAL
    if final_response:
        return RUN_OUTCOME_SUCCESS
    return RUN_OUTCOME_UNKNOWN
