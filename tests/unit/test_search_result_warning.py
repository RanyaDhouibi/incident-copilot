from copilot.api.v1.search import to_result
from copilot.services.search import SearchHit


def hit(warning: str | None) -> SearchHit:
    return SearchHit(
        chunk_id=1,
        source_path="runbooks/search-service.md",
        heading_path="Runbook > Mitigation",
        content="text",
        score=0.5,
        meta={"service": "search-service", "doc_type": "runbook"},
        warning=warning,
    )


def test_the_api_result_carries_the_warning() -> None:
    assert to_result(hit("Runbook last reviewed 2025-06-18")).warning is not None


def test_the_api_result_has_no_warning_by_default() -> None:
    assert to_result(hit(None)).warning is None
