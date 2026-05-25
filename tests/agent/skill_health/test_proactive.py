from agent.skill_health.proactive import maybe_get_skill_health_suggestion
from agent.skill_health.storage import SkillHealthStorage
from hermes_state import SessionDB



def test_maybe_get_skill_health_suggestion(tmp_path):
    db = SessionDB(db_path=tmp_path / "proactive.db")
    try:
        storage = SkillHealthStorage(session_db=db)
        for idx in range(3):
            session_id = f"sess-{idx}"
            db.create_session(session_id, "cli")
            run_id = storage.create_workflow_run(session_id=session_id, source="cli", primary_skill_name="hermes-agent", started_at=100 + idx)
            storage.finish_workflow_run(run_id, outcome="failure", finished_at=101 + idx)
        text = maybe_get_skill_health_suggestion(
            storage,
            config={"skill_health": {"proactive_suggestions": True, "repeated_failure_threshold": 3, "min_runs_for_trend": 1}},
            now=200.0,
        )
        assert text is not None
        assert "hermes-agent" in text
    finally:
        db.close()
