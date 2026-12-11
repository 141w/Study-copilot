from app.ontology.action_semantics import DEFAULT_ACTIONS, check_action, get_action_spec
from app.ontology.metamodel import ActionSpec, StateAssertion
from app.ontology.state_semantics import state_is_active, transition_allowed


def test_default_action_cards_complete():
    assert len(DEFAULT_ACTIONS) == 5
    assert {a.action_type for a in DEFAULT_ACTIONS} == {
        "publish_quiz", "submit_quiz", "query_weak_points", "tbox_extend", "export_ontology"
    }
    assert get_action_spec("publish_quiz").allowed_roles == ("teacher",)


def test_action_preconditions_and_roles():
    ok = check_action("publish_quiz", actor_role="teacher", context={
        "course_exists": True, "quiz_ready": True, "questions_active": True,
    })
    assert ok.allowed
    bad = check_action("publish_quiz", actor_role="student", context={})
    assert not bad.allowed
    assert "role_not_allowed" in bad.failures
    assert any(f.startswith("missing_context:") for f in bad.failures)


def test_state_assertion_time_and_transitions():
    s = StateAssertion("urn:study-copilot:course:c1:Quiz:q1", "quiz_status", "assigned", valid_from="2026-01-01", valid_to="2027-01-01")
    assert state_is_active(s, "2026-06-01")
    assert not state_is_active(s, "2027-01-01")
    assert transition_allowed("quiz_status", "ready", "assigned")
    assert not transition_allowed("quiz_status", "closed", "assigned")
