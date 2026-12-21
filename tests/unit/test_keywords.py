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
