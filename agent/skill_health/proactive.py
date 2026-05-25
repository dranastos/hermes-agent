from __future__ import annotations

"""Optional proactive maintenance suggestions for skill-health."""

from hermes_cli.config import cfg_get

from .patch_candidates import generate_patch_candidates
from .storage import SkillHealthStorage


def maybe_get_skill_health_suggestion(
    storage: SkillHealthStorage | None,
    *,
    config: dict | None = None,
    now: float | None = None,
) -> str | None:
    config = config or {}
    if not bool(cfg_get(config, "skill_health", "proactive_suggestions", default=False)):
        return None
    if storage is None:
        return None
    created = generate_patch_candidates(storage, config=config, now=now)
    if not created:
        return None
    latest = storage.list_open_patch_candidates()
    if not latest:
        return None
    candidate = latest[0]
    return (
        f"Skill-health suggestion: consider patching `{candidate.skill_name}` "
        f"({candidate.reason.lower()})."
    )
