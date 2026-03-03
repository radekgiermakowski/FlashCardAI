"""
UI regression checks for optional Polish meaning on CreateCard.

Run:
    python test_create_card_polish_ui.py
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Case:
    case_id: str
    scenario: str
    passed: bool
    details: str


def has(pattern: str, text: str) -> bool:
    return re.search(pattern, text, flags=re.MULTILINE) is not None


def main() -> int:
    file_path = Path(__file__).resolve().parent / "src" / "pages" / "CreateCard.jsx"
    if not file_path.exists():
        print(f"[FAIL] Missing file: {file_path}")
        return 1

    source = file_path.read_text(encoding="utf-8")

    cases = [
        Case(
            "CP01",
            "CreateCard has toggle state for Polish meaning",
            has(r"generatePolishMeaning", source)
            and has(r"setGeneratePolishMeaning", source),
            "State and setter present",
        ),
        Case(
            "CP02",
            "Generate preview payload sends include_polish_meaning",
            has(r"include_polish_meaning:\s*generatePolishMeaning", source),
            "Payload field present",
        ),
        Case(
            "CP03",
            "Save payload sends polish_meaning",
            has(r"polish_meaning:\s*finalPolishMeaning", source),
            "Save field present",
        ),
        Case(
            "CP04",
            "Toggle control for Polish meaning is rendered",
            has(r"id=\"toggle-polish-meaning\"", source)
            and has(r"Generate short Polish meaning", source),
            "Toggle UI present",
        ),
        Case(
            "CP05",
            "Preview editor includes Polish meaning textarea",
            has(r"id=\"preview-polish-meaning-input\"", source)
            and has(r"Polish meaning", source),
            "Preview field present",
        ),
    ]

    widths = [
        max(len("ID"), max(len(c.case_id) for c in cases)),
        max(len("Scenario"), max(len(c.scenario) for c in cases)),
        len("Result"),
        max(len("Details"), max(len(c.details) for c in cases)),
    ]

    def row(values: list[str]) -> str:
        return "| " + " | ".join(v.ljust(widths[i]) for i, v in enumerate(values)) + " |"

    print("CreateCard Polish meaning UI regression results\n")
    print(row(["ID", "Scenario", "Result", "Details"]))
    print("|-" + "-|-".join("-" * w for w in widths) + "-|")
    for c in cases:
        print(row([c.case_id, c.scenario, "PASS" if c.passed else "FAIL", c.details]))

    return 1 if any(not c.passed for c in cases) else 0


if __name__ == "__main__":
    sys.exit(main())

