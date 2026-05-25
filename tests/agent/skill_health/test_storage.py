from __future__ import annotations

import pytest

from agent.skill_health.storage import SkillHealthStorage
from hermes_state import SessionDB


@pytest.fixture()
def storage(tmp_path):
    db = SessionDB(db_path=tmp_path / "skill_health.db")
    try:
        yield SkillHealthStorage(session_db=db)
    finally:
        db.close()


def _create_session(storage: SkillHealthStorage, session_id: str, source: str = "cli") -> None:
    storage.session_db.create_session(session_id, source)


def test_create_and_finish_workflow_run(storage: SkillHealthStorage):
    _create_session(storage, "sess-1")
    run_id = storage.create_workflow_run(
        session_id="sess-1",
        source="cli",
        primary_skill_name="hermes-agent",
        toolsets=["file", "terminal"],
        metadata={"ticket": 123},
        started_at=100.0,
    )

    storage.finish_workflow_run(
        run_id,
        outcome="success",
        retry_count=2,
        followup_needed=True,
        finished_at=110.0,
    )

    run = storage.get_workflow_run(run_id)
    assert run is not None
    assert run.id == run_id
    assert run.session_id == "sess-1"
    assert run.primary_skill_name == "hermes-agent"
    assert run.outcome == "success"
    assert run.retry_count == 2
    assert run.followup_needed == 1
    assert run.started_at == 100.0
    assert run.finished_at == 110.0
    assert '"file"' in run.toolsets_json


def test_append_event_and_list_events(storage: SkillHealthStorage):
    _create_session(storage, "sess-2", source="gateway")
    run_id = storage.create_workflow_run(session_id="sess-2", source="gateway")
    event_id = storage.append_workflow_event(
        run_id=run_id,
        event_type="workflow_started",
        payload={"phase": "begin"},
        created_at=200.0,
    )

    events = storage.list_workflow_events(run_id)
    assert len(events) == 1
    assert events[0].id == event_id
    assert events[0].event_type == "workflow_started"
    assert '"phase": "begin"' in events[0].payload_json


def test_record_feedback_and_query_by_skill(storage: SkillHealthStorage):
    _create_session(storage, "sess-3")
    run_id = storage.create_workflow_run(
        session_id="sess-3",
        source="cli",
        primary_skill_name="hermes-agent",
    )
    feedback_id = storage.record_skill_feedback(
        run_id=run_id,
        skill_name="hermes-agent",
        feedback_type="wrong_scope",
        excerpt="No, I meant the gateway service.",
        metadata={"source": "telegram"},
        created_at=300.0,
    )

    feedback_rows = storage.get_feedback_for_skill("hermes-agent")
    assert len(feedback_rows) == 1
    assert feedback_rows[0].id == feedback_id
    assert feedback_rows[0].feedback_type == "wrong_scope"
    assert feedback_rows[0].excerpt == "No, I meant the gateway service."


def test_patch_candidate_create_list_and_resolve(storage: SkillHealthStorage):
    candidate_id = storage.create_patch_candidate(
        skill_name="hermes-agent",
        severity="high",
        reason="Repeated failures",
        evidence={"failures": 3},
        created_at=400.0,
    )

    open_candidates = storage.list_open_patch_candidates("hermes-agent")
    assert [candidate.id for candidate in open_candidates] == [candidate_id]
    assert open_candidates[0].status == "open"

    storage.resolve_patch_candidate(
        candidate_id,
        status="patched",
        resolution_notes="Patched after reproducing.",
        resolved_at=401.0,
    )

    assert storage.list_open_patch_candidates("hermes-agent") == []
    row = storage._conn.execute(
        "SELECT status, resolved_at, resolution_notes FROM skill_patch_candidates WHERE id = ?",
        (candidate_id,),
    ).fetchone()
    assert row["status"] == "patched"
    assert row["resolved_at"] == 401.0
    assert row["resolution_notes"] == "Patched after reproducing."


def test_write_snapshot_and_get_latest(storage: SkillHealthStorage):
    snapshot_id = storage.write_skill_health_snapshot(
        skill_name="hermes-agent",
        computed_at=500.0,
        run_count_7d=2,
        run_count_30d=5,
        success_rate_7d=1.0,
        success_rate_30d=0.8,
        correction_rate_30d=0.2,
        retry_avg_30d=1.4,
        last_used_at=499.0,
        last_patched_at=450.0,
        trend="stable",
        is_stale=False,
        metadata={"source": "test"},
    )

    latest = storage.get_latest_snapshot("hermes-agent")
    assert latest is not None
    assert latest.id == snapshot_id
    assert latest.skill_name == "hermes-agent"
    assert latest.run_count_7d == 2
    assert latest.success_rate_30d == 0.8
    assert latest.trend == "stable"
    assert latest.is_stale == 0


def test_recent_runs_returns_newest_first(storage: SkillHealthStorage):
    _create_session(storage, "sess-a")
    _create_session(storage, "sess-b")
    older = storage.create_workflow_run(session_id="sess-a", source="cli", started_at=10.0)
    newer = storage.create_workflow_run(session_id="sess-b", source="cli", started_at=20.0)

    runs = storage.get_recent_workflow_runs(limit=2)
    assert [run.id for run in runs] == [newer, older]
