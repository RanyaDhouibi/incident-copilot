from copilot.rag.freshness import Release, stale_warning

RUNBOOK = {"doc_type": "runbook", "service": "search-service", "last_reviewed": "2025-06-18"}
RELEASES = [
    Release("search-service", "5.0.0", "2026-03-12"),
    Release("search-service", "4.9.0", "2025-01-10"),
    Release("payments-api", "2.14.0", "2026-11-18"),
]


def test_a_newer_release_of_the_same_service_gives_a_warning() -> None:
    warning = stale_warning(RUNBOOK, RELEASES)
    assert warning is not None
    assert [release.version for release in warning.newer] == ["5.0.0"]


def test_releases_of_other_services_and_older_releases_are_ignored() -> None:
    warning = stale_warning(RUNBOOK, RELEASES)
    assert warning is not None
    assert all(release.service == "search-service" for release in warning.newer)
    assert all(release.release_date > "2025-06-18" for release in warning.newer)


def test_a_release_on_the_review_day_is_not_newer() -> None:
    releases = [Release("search-service", "4.9.1", "2025-06-18")]
    assert stale_warning(RUNBOOK, releases) is None


def test_no_warning_when_the_runbook_is_up_to_date() -> None:
    meta = {**RUNBOOK, "last_reviewed": "2026-12-01"}
    assert stale_warning(meta, RELEASES) is None


def test_only_runbooks_are_checked() -> None:
    meta = {**RUNBOOK, "doc_type": "postmortem"}
    assert stale_warning(meta, RELEASES) is None


def test_nothing_can_be_said_without_a_review_date_or_a_service() -> None:
    assert stale_warning({"doc_type": "runbook", "service": "search-service"}, RELEASES) is None
    assert stale_warning({"doc_type": "runbook", "last_reviewed": "2025-06-18"}, RELEASES) is None


def test_newer_releases_are_listed_oldest_first() -> None:
    releases = [
        Release("search-service", "5.1.0", "2026-05-01"),
        Release("search-service", "5.0.0", "2026-03-12"),
    ]
    warning = stale_warning(RUNBOOK, releases)
    assert warning is not None
    assert [release.version for release in warning.newer] == ["5.0.0", "5.1.0"]


def test_the_message_names_the_versions_and_the_review_date() -> None:
    warning = stale_warning(RUNBOOK, RELEASES)
    assert warning is not None
    assert "2025-06-18" in warning.message
    assert "v5.0.0 (2026-03-12)" in warning.message
    assert "1 newer changelog entry" in warning.message
