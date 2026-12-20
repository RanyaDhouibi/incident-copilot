from copilot.rag.embedding_text import embedding_text


def test_the_embedding_text_puts_the_title_path_before_the_content() -> None:
    text = embedding_text("Runbook > Symptom: slow > Mitigation", "1. Roll back.")
    assert text == "Runbook > Symptom: slow > Mitigation\n1. Roll back."
