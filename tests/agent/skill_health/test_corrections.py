from agent.skill_health.corrections import (
    classify_feedback_type,
    detect_user_correction,
    extract_correction_excerpt,
    record_user_correction_if_applicable,
)
from agent.skill_health.storage import SkillHealthStorage
from hermes_state import SessionDB



def test_detect_user_correction_and_type():
    text = "No, I meant the gateway service, not the worker repo."
    assert detect_user_correction(text) is True
    assert classify_feedback_type(text) == "wrong_scope"



def test_extract_correction_excerpt_truncates():
    excerpt = extract_correction_excerpt("x" * 500, max_chars=20)
    assert len(excerpt) == 20
    assert excerpt.endswith("…")



def test_record_user_correction_if_applicable(tmp_path):
    db = SessionDB(db_path=tmp_path / "corrections.db")
    try:
        storage = SkillHealthStorage(session_db=db)
        db.create_session("sess-corr", "cli")
        run_id = storage.create_workflow_run(
            session_id="sess-corr",
            source="cli",
            primary_skill_name="hermes-agent",
            started_at=100.0,
        )
        storage.finish_workflow_run(run_id, outcome="success", finished_at=110.0)

        recorded = record_user_correction_if_applicable(
            storage,
            session_id="sess-corr",
            text="That's wrong format — I asked for a checklist.",
            now=120.0,
        )
        assert recorded is True

        run = storage.get_workflow_run(run_id)
        assert run.user_corrected == 1
        feedback = storage.get_feedback_for_skill("hermes-agent")
        assert len(feedback) == 1
        assert feedback[0].feedback_type == "format_or_style"
        events = storage.list_workflow_events(run_id)
        assert events[-1].event_type == "user_corrected"
    finally:
        db.close()
