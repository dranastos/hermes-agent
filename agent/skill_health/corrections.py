from __future__ import annotations

"""User-correction detection and feedback recording for skill-health."""

import re
from typing import Any

from .models import EVENT_USER_CORRECTED
from .storage import SkillHealthStorage

_CORRECTION_PATTERNS = [
    re.compile(r"\b(no|nah),?\s+(i|we)\s+(meant|mean)\b", re.IGNORECASE),
    re.compile(r"\bthat(?:'s| is)\s+(not|wrong|incorrect)\b", re.IGNORECASE),
    re.compile(r"\byou\s+(misunderstood|missed|forgot|used the wrong)\b", re.IGNORECASE),
    re.compile(r"\bplease\s+(don'?t|stop|use)\b", re.IGNORECASE),
    re.compile(r"\bI asked for\b", re.IGNORECASE),
    re.compile(r"\bnot\s+what\s+i\s+asked\b", re.IGNORECASE),
    re.compile(r"\bwrong\s+(repo|file|service|project|format|approach|tool)\b", re.IGNORECASE),
    re.compile(r"\bshould\s+have\b", re.IGNORECASE),
]


def detect_user_correction(text: str) -> bool:
    if not text or len(text.strip()) < 6:
        return False
    normalized = " ".join(text.strip().split())
    if normalized.endswith("?") and len(normalized.split()) <= 8:
        return False
    return any(pattern.search(normalized) for pattern in _CORRECTION_PATTERNS)


def extract_correction_excerpt(text: str, *, max_chars: int = 240) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 1].rstrip() + "…"


def classify_feedback_type(text: str) -> str:
    lowered = (text or "").lower()
    if any(token in lowered for token in ("wrong repo", "wrong file", "wrong service", "wrong project", "i meant")):
        return "wrong_scope"
    if any(token in lowered for token in ("wrong format", "too verbose", "too short", "format", "style")):
        return "format_or_style"
    if any(token in lowered for token in ("missed", "forgot", "should have", "didn't", "didnt")):
        return "missing_step"
    if any(token in lowered for token in ("stale", "outdated", "doesn't work anymore", "deprecated")):
        return "stale_instruction"
    return "incorrect_result"


def record_user_correction_if_applicable(
    storage: SkillHealthStorage,
    *,
    session_id: str,
    text: str,
    current_run_id: str | None = None,
    now: float | None = None,
) -> bool:
    if not detect_user_correction(text):
        return False
    run = storage.find_recent_run_for_session(
        session_id,
        before_started_at=now,
        exclude_run_id=current_run_id,
        finished_only=True,
    )
    if run is None:
        return False
    excerpt = extract_correction_excerpt(text)
    feedback_type = classify_feedback_type(text)
    storage.mark_run_user_corrected(run.id, corrected=True)
    storage.record_skill_feedback(
        run_id=run.id,
        skill_name=run.primary_skill_name,
        feedback_type=feedback_type,
        excerpt=excerpt,
        metadata={"session_id": session_id},
        created_at=now,
    )
    storage.append_workflow_event(
        run_id=run.id,
        event_type=EVENT_USER_CORRECTED,
        payload={"excerpt": excerpt, "feedback_type": feedback_type},
        created_at=now,
    )
    return True
