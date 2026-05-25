from __future__ import annotations

"""Status rendering for skill-health."""

from .aggregator import compute_all_skill_health
from .storage import SkillHealthStorage


def render_skill_health_status(storage: SkillHealthStorage | None, *, config: dict | None = None, limit: int = 5) -> str:
    config = config or {}
    enabled = bool((config.get("skill_health") or {}).get("enabled", True))
    if storage is None:
        return "Skill health: unavailable"
    if not enabled:
        return "Skill health: disabled"

    snapshots = compute_all_skill_health(storage, config=config, persist=False)
    if not snapshots:
        return "Skill health: no telemetry yet"

    ordered = sorted(
        snapshots.values(),
        key=lambda s: (s.is_stale, -s.correction_rate_30d, s.success_rate_30d, s.skill_name),
        reverse=True,
    )
    lines = ["Skill health:"]
    open_candidates = storage.list_open_patch_candidates()
    if open_candidates:
        lines.append(f"  Open patch candidates: {len(open_candidates)}")
    for snapshot in ordered[:limit]:
        stale_mark = " stale" if snapshot.is_stale else ""
        lines.append(
            f"  - {snapshot.skill_name}: runs30d={snapshot.run_count_30d}, "
            f"success30d={snapshot.success_rate_30d:.0%}, corrections30d={snapshot.correction_rate_30d:.0%}, "
            f"trend={snapshot.trend}{stale_mark}"
        )
    return "\n".join(lines)
