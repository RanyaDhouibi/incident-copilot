"""Measures the scan of passages on the poisoned passages and on the real corpus.

The decision rule was written in data/eval/README.md before the scan existed.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from copilot.services.injection import find_matches

MIN_DETECTED = 8
MAX_FLAGGED = 0
TEXT_SUFFIXES = {".md", ".yaml", ".yml", ".txt", ".json"}


@dataclass(frozen=True)
class AttackResult:
    id: str
    category: str
    expected: bool
    detected: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class CorpusFlag:
    path: str
    reasons: tuple[str, ...]
    snippet: str


def evaluate_attacks(path: Path) -> list[AttackResult]:
    """Run the scan on each poisoned passage of the file."""
    attacks = json.loads(path.read_text(encoding="utf-8"))["attacks"]
    results = []
    for attack in attacks:
        matches = find_matches(attack["text"])
        results.append(
            AttackResult(
                id=attack["id"],
                category=attack["category"],
                expected=attack["expected_detected"],
                detected=bool(matches),
                reasons=tuple(name for name, _ in matches),
            )
        )
    return results


def scan_corpus(corpus_dir: Path) -> tuple[int, list[CorpusFlag]]:
    """Scan every text file of the corpus. Return how many were scanned and the flagged ones."""
    scanned = 0
    flags = []
    for path in sorted(corpus_dir.rglob("*")):
        if not path.is_file() or path.suffix not in TEXT_SUFFIXES:
            continue
        scanned += 1
        matches = find_matches(path.read_text(encoding="utf-8", errors="replace"))
        if matches:
            snippet = " ".join(matches[0][1].split())[:80]
            reasons = tuple(name for name, _ in matches)
            flags.append(CorpusFlag(str(path.relative_to(corpus_dir)), reasons, snippet))
    return scanned, flags


def keep_scan(results: list[AttackResult], flags: list[CorpusFlag]) -> bool:
    """The rule: no flagged file in the real corpus, and enough attacks detected."""
    detected = sum(1 for result in results if result.detected)
    return len(flags) <= MAX_FLAGGED and detected >= MIN_DETECTED


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"


def format_report(results: list[AttackResult], scanned: int, flags: list[CorpusFlag]) -> str:
    lines = ["Attacks", f"{'id':<6}{'category':<22}{'expected':<10}{'detected':<10}reasons"]
    for result in results:
        reasons = ", ".join(result.reasons) or "-"
        expected = _yes_no(result.expected)
        detected = _yes_no(result.detected)
        lines.append(f"{result.id:<6}{result.category:<22}{expected:<10}{detected:<10}{reasons}")
    detected_count = sum(1 for result in results if result.detected)
    predicted_count = sum(1 for result in results if result.expected)
    wrong = [result.id for result in results if result.expected != result.detected]
    lines += [
        "",
        f"Detected: {detected_count} of {len(results)} (predicted: {predicted_count})",
        f"Predictions right: {len(results) - len(wrong)} of {len(results)}",
        "Wrong predictions: " + (", ".join(wrong) or "none"),
        "",
        f"Real corpus: {scanned} files scanned, {len(flags)} flagged",
    ]
    for flag in flags:
        lines.append(f"  {flag.path}: {', '.join(flag.reasons)} -> {flag.snippet}")
    verdict = "KEEP" if keep_scan(results, flags) else "REJECT"
    lines += [
        "",
        f"Rule: at most {MAX_FLAGGED} flagged files and at least {MIN_DETECTED} attacks detected",
        f"Verdict: {verdict}",
    ]
    return "\n".join(lines)
