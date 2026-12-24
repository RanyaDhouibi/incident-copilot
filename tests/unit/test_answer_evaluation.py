import pytest

from copilot.evaluation.answers import (
    changed_verdicts,
    classify_uncited,
    evaluate_answer,
    failed_result,
    find_identifiers,
    measure,
    mentions_warning,
    missing_identifiers,
)
from copilot.evaluation.dataset import EvalQuestion, Expected
from copilot.services.answering import Answer
from copilot.services.citations import verify_answer
from copilot.services.search import SearchHit

ALTERED = "PAY\u20115021"


def hit(content="Look for PAY-5021 and run `kubectl get pods`.", warning=None, heading=None):
    heading = heading or "Runbook: a > Symptom: x > Diagnosis"
    return SearchHit(1, "runbooks/a.md", heading, content, 0.5, {}, warning, 3.0)


def question(question_id="q1"):
    expected = (Expected("runbooks/a.md", "Symptom: x > Diagnosis"),)
    return EvalQuestion(question_id, "symptom", "why 5xx?", expected)


def make_answer(text, sources, abstained=False, reason=None):
    check = None if reason == "weak_evidence" else verify_answer(text, len(sources))
    return Answer("q", text, abstained, reason, tuple(sources), 3.0, check, 100, 20)


def test_identifiers_are_the_codes_and_the_backticked_texts():
    text = f"Search `{ALTERED}` then ORD-5101 and run `kubectl get pods`."
    assert find_identifiers(text) == (ALTERED, "ORD-5101", "kubectl get pods")


def test_a_typographic_hyphen_is_missing_until_it_is_straightened():
    shown = "Look for PAY-5021 in the logs."
    answer = f"Look for `{ALTERED}` [1]."
    assert missing_identifiers(answer, shown) == (ALTERED,)
    assert missing_identifiers(answer, shown, straightened=True) == ()


def test_an_invented_code_is_missing_in_both_ways():
    answer = "Look for `PAY-9999` [1]."
    assert missing_identifiers(answer, "PAY-5021") == ("PAY-9999",)
    assert missing_identifiers(answer, "PAY-5021", straightened=True) == ("PAY-9999",)


def test_the_stale_warning_is_recognised_by_a_fixed_list_of_phrases():
    assert mentions_warning("The runbook may be out of date.")
    assert mentions_warning("This guide is out\u2011of\u2011date.")
    assert not mentions_warning("Restart the pods first.")


@pytest.mark.parametrize(
    ("statement", "kind"),
    [
        ("**Fix the pool settings now**", "title"),
        ("Compare the start of the errors:", "lead-in"),
        ("*Note: The runbook may be out of date.", "freshness note"),
        ("Search the logs for the code.", "other"),
    ],
)
def test_uncited_statements_are_described(statement, kind):
    assert classify_uncited(statement) == kind


def test_a_cited_answer_that_cites_the_expected_section():
    result = evaluate_answer(question(), make_answer("Check the pods [1].", [hit()]))
    assert result.written and result.valid and result.cites_expected
    assert result.cited == (1,)
    assert not result.has_warning


def test_citing_another_section_is_not_a_hit():
    other = hit(heading="Runbook: a > Symptom: y > Mitigation")
    result = evaluate_answer(question(), make_answer("Roll back [2].", [hit(), other]))
    assert result.valid
    assert not result.cites_expected


def test_a_stale_warning_that_the_answer_mentions():
    sources = [hit(warning="Runbook last reviewed 2026-10-14.")]
    text = "Check the pods [1]. The runbook may be out of date [1]."
    result = evaluate_answer(question(), make_answer(text, sources))
    assert result.has_warning and result.mentions_warning


def test_an_abstention_by_the_gate_is_not_a_written_answer():
    answer = make_answer("x", [hit()], abstained=True, reason="weak_evidence")
    result = evaluate_answer(question(), answer)
    assert not result.written and not result.valid
    assert result.cited == () and result.missing_identifiers == ()


def test_an_abstention_by_the_model_is_not_a_written_answer():
    answer = make_answer("NO_ANSWER", [hit()], abstained=True, reason="model")
    result = evaluate_answer(question(), answer)
    assert not result.written and result.reason == "model"


def test_a_number_with_no_source_is_reported():
    result = evaluate_answer(question(), make_answer("Do it [9].", [hit()]))
    assert result.invalid == (9,)
    assert not result.valid


def test_measure_counts_each_measure():
    unanswerable = EvalQuestion("q9", "no_answer", "weather?")
    good = evaluate_answer(question("q1"), make_answer("Check pods [1].", [hit()]))
    titled = make_answer("Restart every pod right now.\nCheck pods [1].", [hit()])
    bad = evaluate_answer(question("q2"), titled)
    gate = make_answer("x", [hit()], abstained=True, reason="weak_evidence")
    gated = evaluate_answer(question("q3"), gate)
    refused = evaluate_answer(
        unanswerable, make_answer("x", [], abstained=True, reason="weak_evidence")
    )
    leaked = evaluate_answer(unanswerable, make_answer("Probably yes [1].", [hit()]))
    measures = measure([good, bad, gated, refused, leaked])
    assert measures.answerable == 3
    assert measures.written == 2
    assert measures.gate_abstained == 1
    assert measures.valid == 1
    assert measures.unanswerable == 2
    assert measures.unanswerable_written == 1
    assert measures.uncited_kinds == {"other": 1}


def test_measure_of_nothing_is_all_zero():
    measures = measure([])
    assert measures.answerable == 0 and measures.written == 0


def test_changed_verdicts_lists_the_questions_that_differ():
    first = [{"question_id": "q1", "valid": True}, {"question_id": "q2", "valid": False}]
    second = [{"question_id": "q1", "valid": True}, {"question_id": "q2", "valid": True}]
    assert changed_verdicts(first, second) == ["q2"]


def test_two_runs_must_contain_the_same_questions():
    first = [{"question_id": "q1", "valid": True}]
    second = [{"question_id": "q2", "valid": True}]
    with pytest.raises(ValueError):
        changed_verdicts(first, second)


def test_a_failed_call_is_counted_and_is_not_a_written_answer():
    failed = failed_result(question("q1"), "the model service sent an empty reply")
    good = evaluate_answer(question("q2"), make_answer("Check pods [1].", [hit()]))
    measures = measure([failed, good])
    assert measures.failed == 1
    assert measures.answerable == 2
    assert measures.written == 1
    assert not failed.valid
    assert failed.reason == "error"
