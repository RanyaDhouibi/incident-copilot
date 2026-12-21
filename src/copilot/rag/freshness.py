from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any


@dataclass(frozen=True)
class Release:
    """One entry of the release changelog."""

    service: str
    version: str
    release_date: str


@dataclass(frozen=True)
class StaleWarning:
    """Changes that happened after a runbook was last reviewed."""

    service: str
    reviewed: str
    newer: tuple[Release, ...]

    @property
    def message(self) -> str:
        count = len(self.newer)
        noun = "entry" if count == 1 else "entries"
        versions = ", ".join(f"v{r.version} ({r.release_date})" for r in self.newer)
        return (
            f"Runbook last reviewed {self.reviewed}; {count} newer changelog {noun} "
            f"for {self.service}: {versions}. The procedure may be out of date."
        )


def stale_warning(meta: dict[str, Any], releases: Iterable[Release]) -> StaleWarning | None:
    """Warn when the changelog has entries newer than the runbook's last review.

    Only runbooks are checked. A release on the review day itself is not newer. When the
    service or the review date is unknown, nothing can be said and there is no warning.
    """
    if meta.get("doc_type") != "runbook":
        return None
    service = meta.get("service")
    reviewed = meta.get("last_reviewed")
    if not service or not reviewed:
        return None
    reviewed_on = date.fromisoformat(str(reviewed))
    newer = sorted(
        (
            release
            for release in releases
            if release.service == service and date.fromisoformat(release.release_date) > reviewed_on
        ),
        key=lambda release: release.release_date,
    )
    if not newer:
        return None
    return StaleWarning(service=service, reviewed=str(reviewed), newer=tuple(newer))
