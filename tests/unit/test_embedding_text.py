from copilot.rag.embedding_text import embedding_text


def test_the_embedding_text_puts_the_title_path_before_the_content() -> None:
    text = embedding_text("Runbook > Symptom: slow > Mitigation", "1. Roll back.")
    assert text == "Runbook > Symptom: slow > Mitigation\n1. Roll back."


def test_the_service_and_document_type_come_first_when_known() -> None:
    meta = {"service": "payments-api", "doc_type": "runbook"}
    text = embedding_text("Runbook > Mitigation", "1. Roll back.", meta)
    assert text == "payments-api runbook\nRunbook > Mitigation\n1. Roll back."


def test_missing_metadata_is_skipped() -> None:
    assert embedding_text("A > B", "text", {}) == "A > B\ntext"
    assert (
        embedding_text("A > B", "text", {"service": "payments-api"}) == "payments-api\nA > B\ntext"
    )
