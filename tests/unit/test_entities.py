from copilot.rag.entities import extract_services

KNOWN = ["payments-api", "payments-worker", "search-service"]


def test_a_service_named_in_a_question_is_found() -> None:
    assert extract_services("payments-api returns 5xx after the deploy", KNOWN) == ["payments-api"]


def test_the_hyphen_may_be_written_as_a_space_and_case_is_ignored() -> None:
    assert extract_services("PAYMENTS API is down", KNOWN) == ["payments-api"]


def test_punctuation_around_the_name_is_fine() -> None:
    assert extract_services("Is payments-api's pool saturated?", KNOWN) == ["payments-api"]


def test_two_services_are_both_returned() -> None:
    found = extract_services("how is payments-worker different from payments-api?", KNOWN)
    assert set(found) == {"payments-api", "payments-worker"}


def test_a_part_of_a_name_or_a_longer_identifier_is_not_a_match() -> None:
    assert extract_services("the payments queue is backed up", KNOWN) == []
    assert extract_services("payments-api-v2 is slow", KNOWN) == []
    assert extract_services("see my-payments-api", KNOWN) == []


def test_nothing_is_found_when_no_service_is_named() -> None:
    assert extract_services("catalog search is slow", KNOWN) == []
