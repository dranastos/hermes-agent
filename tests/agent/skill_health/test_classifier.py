from agent.skill_health.classifier import classify_run_outcome


def test_classify_run_outcome_success():
    outcome = classify_run_outcome({"completed": True, "final_response": "done", "partial": False, "interrupted": False})
    assert outcome == "success"



def test_classify_run_outcome_partial_when_interrupted():
    outcome = classify_run_outcome({"completed": False, "final_response": "", "interrupted": True})
    assert outcome == "partial"



def test_classify_run_outcome_failure_on_error():
    outcome = classify_run_outcome({"completed": False}, error=RuntimeError("boom"))
    assert outcome == "failure"
