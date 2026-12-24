from copilot.services.citations import normalise_output, verify_answer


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


def test_wide_brackets_and_odd_hyphens_are_rewritten():
    text = normalise_output("See PAY\u20115021 \u30101\u3011\u30102\u2020L3\u3011.")
    assert text == "See PAY-5021 [1][2]."


def test_titles_and_lead_ins_are_not_claims():
    answer = "**How to fix the queue**\nDo these steps in this order:\n1. Move the message [1]."
    assert verify_answer(answer, 1).is_valid


def test_a_citation_on_its_own_line_covers_the_line_before():
    assert verify_answer("The limit is 40 per second.\n[1]", 1).is_valid


def test_a_code_block_needs_a_citation_next_to_it():
    block = "```bash\nmqctl dlq move\n```"
    assert verify_answer(f"Run this command [1]:\n{block}", 1).is_valid
    uncited = f"Restart it first [1].\nThen wait a while [1].\nRun:\n{block}"
    assert not verify_answer(uncited, 1).is_valid


def test_a_bold_sentence_is_still_a_claim():
    answer = "Check the queue [1].\n**Never purge the settlement queue.**"
    assert not verify_answer(answer, 1).is_valid
