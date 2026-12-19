from pathlib import Path

from copilot.services.ingestion import discover_sources

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def test_the_14_source_documents_are_listed_in_a_stable_order() -> None:
    paths = discover_sources(CORPUS)
    assert len(paths) == 14
    assert paths[0] == "runbooks/auth-service.md"
    assert paths[-2:] == ["alerts/alerts.yaml", "changelog/CHANGELOG.md"]
    assert "services.yaml" not in paths
    assert paths == discover_sources(CORPUS)
