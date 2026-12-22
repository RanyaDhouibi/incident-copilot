from copilot.services.citations import verify_answer


def test_exact_marker_is_a_valid_abstention() -> None:
    check = verify_answer("  NO_ANSWER \n", 3)
    assert check.abstained
    assert check.is_valid


def test_cited_answer_is_valid() -> None:
    check = verify_answer("Restart the pod first [1]. Then check the logs [2].", 2)
    assert check.cited == (1, 2)
    assert check.is_valid


def test_citation_of_a_missing_source_is_invalid() -> None:
    check = verify_answer("Restart the pod now [3].", 2)
    assert check.cited == (3,)
    assert check.invalid == (3,)
    assert not check.is_valid


def test_uncited_sentence_is_reported() -> None:
    check = verify_answer("Restart the pod now [1]. Then wait ten minutes for recovery.", 2)
    assert check.uncited == ("Then wait ten minutes for recovery.",)
    assert not check.is_valid


def test_numbered_list_with_citations_is_valid() -> None:
    answer = "1. Restart the payments pod [1]\n2. Check the worker logs carefully [2]"
    assert verify_answer(answer, 2).is_valid


def test_short_headings_need_no_citation() -> None:
    check = verify_answer("Steps:\n1. Restart the payments pod [1]", 1)
    assert check.uncited == ()
    assert check.is_valid


def test_grouped_citations_are_read() -> None:
    check = verify_answer("Both runbooks agree on this fix [1, 2].", 2)
    assert check.cited == (1, 2)
    assert check.is_valid


def test_citation_after_the_period_stays_attached() -> None:
    check = verify_answer("Restart the pod now. [1]", 1)
    assert check.uncited == ()
    assert check.is_valid


def test_marker_mixed_with_text_is_invalid() -> None:
    check = verify_answer("NO_ANSWER but maybe restart the pod [1].", 1)
    assert check.mixed_abstention
    assert not check.abstained
    assert not check.is_valid


def test_empty_answer_and_answer_without_sources_are_invalid() -> None:
    assert not verify_answer("", 2).is_valid
    assert verify_answer("Restart the pod now [1].", 0).invalid == (1,)
