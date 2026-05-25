from __future__ import annotations

from agent.skill_health.logger import SkillHealthLogger
from hermes_state import SessionDB


def test_logger_start_finish_and_skill_load(tmp_path):
    db = SessionDB(db_path=tmp_path / "logger.db")
    try:
        db.create_session("sess-logger", "cli")
        logger = SkillHealthLogger.from_config(
            config={"skill_health": {"enabled": True}},
            session_db=db,
            session_id="sess-logger",
            platform="cli",
            parent_session_id=None,
            toolsets=["file", "terminal"],
            provider="openrouter",
            model="test-model",
        )

        run_id = logger.start_run(metadata={"entry": "test"})
        assert run_id is not None

        logger.log_skill_loaded("hermes-agent", payload={"via": "skill_view"})
        logger.mark_retry(reason="json_repair")
        logger.finish_success(metadata={"completed": True})

        run = db._conn.execute(
            "SELECT primary_skill_name, outcome, retry_count FROM workflow_runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        assert run["primary_skill_name"] == "hermes-agent"
        assert run["outcome"] == "success"
        assert run["retry_count"] == 1

        event_rows = db._conn.execute(
            "SELECT event_type, payload_json FROM workflow_events WHERE run_id = ? ORDER BY id",
            (run_id,),
        ).fetchall()
        event_types = [row["event_type"] for row in event_rows]
        assert event_types == [
            "workflow_started",
            "skill_loaded",
            "workflow_retried",
            "workflow_finished",
        ]
        assert '"skill_name": "hermes-agent"' in event_rows[1]["payload_json"]
    finally:
        db.close()


def test_logger_disabled_is_noop(tmp_path):
    db = SessionDB(db_path=tmp_path / "logger_disabled.db")
    try:
        db.create_session("sess-disabled", "cli")
        logger = SkillHealthLogger.from_config(
            config={"skill_health": {"enabled": False}},
            session_db=db,
            session_id="sess-disabled",
            platform="cli",
            parent_session_id=None,
            toolsets=[],
            provider="",
            model="",
        )
        assert logger.start_run() is None
        logger.log_skill_loaded("hermes-agent")
        logger.mark_retry(reason="noop")
        logger.finish_success()

        count = db._conn.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0]
        assert count == 0
    finally:
        db.close()


def test_logger_source_normalization_prefers_gateway_platform(tmp_path):
    db = SessionDB(db_path=tmp_path / "logger_source.db")
    try:
        db.create_session("sess-gw", "telegram")
        logger = SkillHealthLogger.from_config(
            config={"skill_health": {"enabled": True}},
            session_db=db,
            session_id="sess-gw",
            platform="telegram",
            parent_session_id=None,
            toolsets=[],
            provider="",
            model="",
        )
        assert logger.source == "gateway"
    finally:
        db.close()
