from agent.skill_health.aggregator import compute_all_skill_health, compute_skill_health
from agent.skill_health.storage import SkillHealthStorage
from hermes_state import SessionDB



def _seed(storage: SkillHealthStorage):
    storage.session_db.create_session("s1", "cli")
    storage.session_db.create_session("s2", "cli")
    r1 = storage.create_workflow_run(session_id="s1", source="cli", primary_skill_name="hermes-agent", started_at=1000.0)
    storage.finish_workflow_run(r1, outcome="success", retry_count=0, finished_at=1001.0)
    r2 = storage.create_workflow_run(session_id="s2", source="cli", primary_skill_name="hermes-agent", started_at=1100.0)
    storage.finish_workflow_run(r2, outcome="failure", retry_count=2, finished_at=1101.0)
    storage.record_skill_feedback(run_id=r2, skill_name="hermes-agent", feedback_type="incorrect_result", excerpt="wrong", created_at=1102.0)
    return r1, r2



def test_compute_skill_health(tmp_path):
    db = SessionDB(db_path=tmp_path / "agg.db")
    try:
        storage = SkillHealthStorage(session_db=db)
        _seed(storage)
        snap = compute_skill_health(
            storage,
            "hermes-agent",
            now=1103.0,
            config={"skill_health": {"stale_after_days": 1, "min_runs_for_trend": 1}},
        )
        assert snap.run_count_30d == 2
        assert snap.success_rate_30d == 0.5
        assert snap.correction_rate_30d == 0.5
        assert snap.retry_avg_30d == 1.0
        assert snap.trend in {"stable", "worsening", "improving"}
        latest = storage.get_latest_snapshot("hermes-agent")
        assert latest is not None
    finally:
        db.close()



def test_compute_all_skill_health(tmp_path):
    db = SessionDB(db_path=tmp_path / "agg_all.db")
    try:
        storage = SkillHealthStorage(session_db=db)
        _seed(storage)
        snaps = compute_all_skill_health(storage, now=1103.0, config={"skill_health": {"min_runs_for_trend": 1}})
        assert "hermes-agent" in snaps
    finally:
        db.close()
