from unittest.mock import MagicMock, patch

from run_agent import AIAgent
from hermes_state import SessionDB
from agent.skill_health.storage import SkillHealthStorage


def _make_tool_defs(*names: str) -> list:
    return [
        {
            "type": "function",
            "function": {
                "name": n,
                "description": f"{n} tool",
                "parameters": {"type": "object", "properties": {}},
            },
        }
        for n in names
    ]



def _make_agent(tmp_path):
    with (
        patch("run_agent.get_tool_definitions", return_value=_make_tool_defs("skill_view", "skill_manage")),
        patch("run_agent.check_toolset_requirements", return_value={}),
        patch("run_agent.OpenAI"),
    ):
        agent = AIAgent(
            api_key="test-key-1234567890",
            base_url="https://openrouter.ai/api/v1",
            quiet_mode=True,
            skip_context_files=True,
            skip_memory=True,
        )
    agent.client = MagicMock()
    agent._agent_cfg = {"skill_health": {"enabled": True}}
    agent._session_db = SessionDB(db_path=tmp_path / "run_agent_skill_health.db")
    agent._skill_health_logger = agent._create_skill_health_logger()
    return agent



def test_run_agent_skill_view_and_patch_resolve_candidates(tmp_path):
    agent = _make_agent(tmp_path)
    try:
        db = agent._session_db
        db.create_session(agent.session_id, "cli")
        storage = SkillHealthStorage(session_db=db)
        agent._skill_health_logger.start_run(metadata={})
        storage.create_patch_candidate(skill_name="hermes-agent", severity="high", reason="Repeated failures")

        agent._skill_health_on_tool_complete("skill_view", {"name": "hermes-agent"}, "{}")
        agent._skill_health_on_tool_complete("skill_manage", {"action": "patch", "name": "hermes-agent"}, "{}")
        agent._finalize_skill_health_run(result={"completed": True, "final_response": "done", "partial": False, "interrupted": False})

        run = storage.get_workflow_run(agent._skill_health_logger.run_id)
        assert run.primary_skill_name == "hermes-agent"
        assert run.outcome == "success"
        events = storage.list_workflow_events(run.id)
        event_types = [event.event_type for event in events]
        assert "skill_loaded" in event_types
        assert "skill_patched" in event_types
        assert storage.list_open_patch_candidates("hermes-agent") == []
    finally:
        agent._session_db.close()



def test_run_agent_correction_marks_previous_run(tmp_path):
    agent = _make_agent(tmp_path)
    try:
        db = agent._session_db
        db.create_session(agent.session_id, "cli")
        storage = SkillHealthStorage(session_db=db)
        prior_run_id = storage.create_workflow_run(
            session_id=agent.session_id,
            source="cli",
            primary_skill_name="hermes-agent",
            started_at=100.0,
        )
        storage.finish_workflow_run(prior_run_id, outcome="success", finished_at=101.0)

        from agent.skill_health.corrections import record_user_correction_if_applicable

        recorded = record_user_correction_if_applicable(
            storage,
            session_id=agent.session_id,
            text="No, I meant the Hermes repo, not the website project.",
            now=102.0,
        )
        assert recorded is True
        run = storage.get_workflow_run(prior_run_id)
        assert run.user_corrected == 1
    finally:
        agent._session_db.close()
