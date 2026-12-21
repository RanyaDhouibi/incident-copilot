from copilot.rag.keywords import build_tsquery


def test_every_word_becomes_an_optional_quoted_term() -> None:
    assert build_tsquery("I see PAY-5034 in the logs") == (
        "'i' | 'see' | 'pay-5034' | 'in' | 'the' | 'logs'"
    )


def test_a_repeated_word_appears_once() -> None:
    assert build_tsquery("pool Pool POOL") == "'pool'"


def test_a_text_without_word_gives_an_empty_query() -> None:
    assert build_tsquery("?! ...") == ""


def test_characters_that_could_break_the_syntax_are_dropped() -> None:
    assert build_tsquery("it's a | b & !c") == "'it' | 's' | 'a' | 'b' | 'c'"


def test_an_error_code_is_extracted_from_a_question() -> None:
    from copilot.rag.keywords import extract_codes

    assert extract_codes("I see PAY-5034 in the logs") == ["PAY-5034"]


def test_codes_are_upper_cased_and_listed_once_in_order() -> None:
    from copilot.rag.keywords import extract_codes

    assert extract_codes("pay-5034 and AUTH-4012, PAY-5034 again") == ["PAY-5034", "AUTH-4012"]


def test_other_identifiers_are_not_error_codes() -> None:
    from copilot.rag.keywords import extract_codes

    assert extract_codes("see PM-2026-031, HTTP 429, v2.14.0 and 5xx") == []


def test_the_codes_of_a_question_make_a_quoted_query() -> None:
    from copilot.rag.keywords import extract_codes

    assert build_tsquery(" ".join(extract_codes("what is PAY-5034?"))) == "'pay-5034'"
