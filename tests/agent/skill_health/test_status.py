from agent.skill_health.status import render_skill_health_status
from agent.skill_health.storage import SkillHealthStorage
from hermes_state import SessionDB



def test_render_skill_health_status(tmp_path):
    db = SessionDB(db_path=tmp_path / "status.db")
    try:
        storage = SkillHealthStorage(session_db=db)
        db.create_session("sess-status", "cli")
        run_id = storage.create_workflow_run(
            session_id="sess-status",
            source="cli",
            primary_skill_name="hermes-agent",
            started_at=1000.0,
        )
        storage.finish_workflow_run(run_id, outcome="success", finished_at=1001.0)
        text = render_skill_health_status(storage, config={"skill_health": {"enabled": True, "min_runs_for_trend": 1}})
        assert "Skill health:" in text
        assert "hermes-agent" in text
    finally:
        db.close()



def test_render_skill_health_status_disabled(tmp_path):
    db = SessionDB(db_path=tmp_path / "status_disabled.db")
    try:
        storage = SkillHealthStorage(session_db=db)
        text = render_skill_health_status(storage, config={"skill_health": {"enabled": False}})
        assert text == "Skill health: disabled"
    finally:
        db.close()
