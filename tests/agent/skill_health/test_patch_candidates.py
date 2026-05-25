from agent.skill_health.patch_candidates import generate_patch_candidates, resolve_candidates_for_skill_patch
from agent.skill_health.storage import SkillHealthStorage
from hermes_state import SessionDB



def _seed_failures(storage: SkillHealthStorage):
    for idx in range(3):
        session_id = f"sess-{idx}"
        storage.session_db.create_session(session_id, "cli")
        run_id = storage.create_workflow_run(
            session_id=session_id,
            source="cli",
            primary_skill_name="hermes-agent",
            started_at=1000.0 + idx,
        )
        storage.finish_workflow_run(run_id, outcome="failure", finished_at=1000.5 + idx)



def test_generate_and_resolve_patch_candidates(tmp_path):
    db = SessionDB(db_path=tmp_path / "candidates.db")
    try:
        storage = SkillHealthStorage(session_db=db)
        _seed_failures(storage)
        created = generate_patch_candidates(
            storage,
            config={"skill_health": {"repeated_failure_threshold": 3, "min_runs_for_trend": 1}},
            now=2000.0,
        )
        assert len(created) == 1
        open_candidates = storage.list_open_patch_candidates("hermes-agent")
        assert len(open_candidates) == 1
        resolved = resolve_candidates_for_skill_patch(storage, "hermes-agent", patch_metadata={"action": "patch"}, resolved_at=2001.0)
        assert resolved == created
        assert storage.list_open_patch_candidates("hermes-agent") == []
    finally:
        db.close()
