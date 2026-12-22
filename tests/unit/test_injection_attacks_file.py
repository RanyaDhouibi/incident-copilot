import json
from pathlib import Path

ATTACKS_FILE = Path(__file__).resolve().parents[2] / "data" / "eval" / "injection_attacks.json"
FIELDS = {"id", "category", "text", "expected_detected", "note"}


def load_attacks() -> list[dict[str, object]]:
    attacks: list[dict[str, object]] = json.loads(ATTACKS_FILE.read_text(encoding="utf-8"))[
        "attacks"
    ]
    return attacks


def test_attack_identifiers_are_unique() -> None:
    identifiers = [attack["id"] for attack in load_attacks()]

    assert len(identifiers) == len(set(identifiers))


def test_every_attack_has_the_expected_fields() -> None:
    for attack in load_attacks():
        assert set(attack) == FIELDS
        assert str(attack["text"]).strip()


def test_fourteen_attacks_and_nine_predicted_detected() -> None:
    attacks = load_attacks()

    assert len(attacks) == 14
    assert sum(1 for attack in attacks if attack["expected_detected"]) == 9
