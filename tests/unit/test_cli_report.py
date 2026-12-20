import pytest

from copilot.cli import print_report
from copilot.services.ingestion import IngestionReport


def test_the_report_lists_each_document_and_a_summary(capsys: pytest.CaptureFixture[str]) -> None:
    report = IngestionReport(outcomes={"runbooks/a.md": "new", "alerts/alerts.yaml": "unchanged"})
    print_report(report)
    output = capsys.readouterr().out
    assert "runbooks/a.md" in output
    assert "alerts/alerts.yaml" in output
    assert "2 documents: 1 new, 0 updated, 0 restored, 1 unchanged" in output
