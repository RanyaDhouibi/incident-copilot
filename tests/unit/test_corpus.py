from datetime import date
from pathlib import Path
from typing import Any

import yaml

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
REFERENCE_DATE = date(2026, 12, 1)
SEVERITIES = {"SEV1", "SEV2", "SEV3"}


def split_front_matter(path: Path) -> tuple[dict[str, Any], str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path.name} has no front matter"
    _, front, body = text.split("---\n", 2)
    return yaml.safe_load(front), body


def load_yaml(relative_path: str) -> Any:
    return yaml.safe_load((CORPUS / relative_path).read_text(encoding="utf-8"))


def service_names() -> set[str]:
    return {service["name"] for service in load_yaml("services.yaml")["services"]}


def markdown_documents() -> list[Path]:
    return sorted(CORPUS.glob("runbooks/*.md")) + sorted(CORPUS.glob("postmortems/*.md"))


def runbook_review_dates() -> dict[str, date]:
    reviewed: dict[str, date] = {}
    for path in CORPUS.glob("runbooks/*.md"):
        meta, _ = split_front_matter(path)
        reviewed[meta["service"]] = meta["last_reviewed"]
    return reviewed


def test_corpus_contains_the_expected_documents() -> None:
    assert len(list(CORPUS.glob("runbooks/*.md"))) == 6
    assert len(list(CORPUS.glob("postmortems/*.md"))) == 6
    assert (CORPUS / "alerts" / "alerts.yaml").exists()
    assert (CORPUS / "changelog" / "CHANGELOG.md").exists()


def test_front_matter_is_complete_and_valid() -> None:
    services = service_names()
    for path in markdown_documents():
        meta, body = split_front_matter(path)
        assert meta["doc_type"] in {"runbook", "postmortem"}, path.name
        assert meta["service"] in services, path.name
        assert isinstance(meta["last_reviewed"], date), path.name
        assert meta["last_reviewed"] <= REFERENCE_DATE, path.name
        assert body.strip(), path.name


def test_runbook_file_names_match_their_service() -> None:
    for path in CORPUS.glob("runbooks/*.md"):
        meta, _ = split_front_matter(path)
        assert path.stem == meta["service"]


def test_postmortems_have_an_incident_id_and_a_severity() -> None:
    for path in CORPUS.glob("postmortems/*.md"):
        meta, _ = split_front_matter(path)
        assert path.name.startswith(meta["incident_id"]), path.name
        assert meta["severity"] in SEVERITIES, path.name


def test_alerts_reference_known_services_and_existing_runbooks() -> None:
    services = service_names()
    alerts = load_yaml("alerts/alerts.yaml")["alerts"]
    assert len(alerts) == 17
    for alert in alerts:
        assert alert["service"] in services, alert["name"]
        assert alert["severity"] in SEVERITIES, alert["name"]
        if alert["runbook"] is not None:
            assert (CORPUS / alert["runbook"]).exists(), alert["name"]


def test_one_service_has_no_runbook_so_abstention_can_be_tested() -> None:
    assert service_names() - set(runbook_review_dates()) == {"recommendation-service"}


def test_two_runbooks_are_stale_so_freshness_can_be_tested() -> None:
    stale = {
        service
        for service, reviewed in runbook_review_dates().items()
        if (REFERENCE_DATE - reviewed).days > 365
    }
    assert stale == {"search-service", "notification-service"}
