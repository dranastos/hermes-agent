from agent.skill_health.retention import doctor_skill_health, prune_skill_health_data
from agent.skill_health.storage import SkillHealthStorage
from hermes_state import SessionDB



def test_prune_skill_health_data(tmp_path):
    db = SessionDB(db_path=tmp_path / "retention.db")
    try:
        storage = SkillHealthStorage(session_db=db)
        db.create_session("sess-old", "cli")
        run_id = storage.create_workflow_run(
            session_id="sess-old",
            source="cli",
            primary_skill_name="hermes-agent",
            started_at=10.0,
        )
        storage.finish_workflow_run(run_id, outcome="success", finished_at=11.0)
        storage.append_workflow_event(run_id=run_id, event_type="workflow_finished", created_at=11.0)
        storage.record_skill_feedback(run_id=run_id, skill_name="hermes-agent", feedback_type="incorrect_result", excerpt="old", created_at=11.0)
        storage.create_patch_candidate(skill_name="hermes-agent", severity="low", reason="old", created_at=11.0, status="patched")
        storage.write_skill_health_snapshot(
            skill_name="hermes-agent",
            computed_at=11.0,
            run_count_7d=1,
            run_count_30d=1,
            success_rate_7d=1.0,
            success_rate_30d=1.0,
            correction_rate_30d=0.0,
            retry_avg_30d=0.0,
            last_used_at=10.0,
            last_patched_at=None,
            trend="stable",
            is_stale=False,
            metadata={},
        )
        counts = prune_skill_health_data(storage, retention_days=1, now=200000.0)
        assert counts["workflow_runs"] >= 1
    finally:
        db.close()



def test_doctor_skill_health(tmp_path):
    db = SessionDB(db_path=tmp_path / "doctor.db")
    try:
        storage = SkillHealthStorage(session_db=db)
        report = doctor_skill_health(storage, config={"skill_health": {"enabled": True}})
        assert report["status"] in {"ok", "warn"}
        assert report["enabled"] is True
    finally:
        db.close()
