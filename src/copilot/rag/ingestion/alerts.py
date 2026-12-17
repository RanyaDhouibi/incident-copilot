from typing import Any

import yaml

from copilot.rag.ingestion.chunking import ChunkDraft
from copilot.rag.ingestion.parsing import ParseError

REQUIRED_FIELDS = ("name", "service", "severity", "expr", "summary", "description")
PATH_PREFIX = "Alerts"


def chunk_alerts(text: str) -> list[ChunkDraft]:
    """One chunk per alert definition, written as readable text."""
    data = yaml.safe_load(text)
    if not isinstance(data, dict) or not isinstance(data.get("alerts"), list):
        raise ParseError("alerts file must contain an 'alerts' list")
    drafts: list[ChunkDraft] = []
    for position, alert in enumerate(data["alerts"]):
        if not isinstance(alert, dict):
            raise ParseError(f"alert #{position} must be a mapping")
        missing = [key for key in REQUIRED_FIELDS if key not in alert]
        if missing:
            raise ParseError(f"alert #{position} is missing: {', '.join(missing)}")
        drafts.append(
            ChunkDraft(
                heading_path=f"{PATH_PREFIX} > {alert['name']}",
                content=_alert_text(alert),
                position=position,
                meta={
                    "service": alert["service"],
                    "severity": alert["severity"],
                    "alert_name": alert["name"],
                    "runbook": alert.get("runbook"),
                },
            )
        )
    return drafts


def _alert_text(alert: dict[str, Any]) -> str:
    lines = [
        f"Alert {alert['name']} ({alert['severity']}) on {alert['service']}.",
        f"Summary: {alert['summary']}",
        f"Description: {alert['description']}",
        f"Condition: {alert['expr']} for {alert.get('for', '0m')}",
    ]
    codes = alert.get("error_codes") or []
    if codes:
        lines.append(f"Error codes: {', '.join(codes)}")
    runbook = alert.get("runbook")
    lines.append(f"Runbook: {runbook}" if runbook else "Runbook: none")
    return "\n".join(lines)
