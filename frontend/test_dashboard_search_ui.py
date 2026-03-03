"""
UI regression checks for Dashboard flashcard search.

Run:
    python test_dashboard_search_ui.py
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
    file_path = Path(__file__).resolve().parent / "src" / "pages" / "Dashboard.jsx"
    if not file_path.exists():
        print(f"[FAIL] Missing file: {file_path}")
        return 1

    source = file_path.read_text(encoding="utf-8")

    cases = [
        Case(
            "DS01",
            "Dashboard uses searchCards API",
            has(r"searchCards", source),
            "searchCards reference exists",
        ),
        Case(
            "DS02",
            "Search input rendered",
            has(r"id=\"dashboard-card-search-input\"", source),
            "Search input id present",
        ),
        Case(
            "DS03",
            "Search action button rendered",
            has(r"id=\"dashboard-card-search-btn\"", source),
            "Search button id present",
        ),
        Case(
            "DS04",
            "No-result info rendered",
            has(r"dashboard-card-search-empty-state", source)
            and has(r"does\s+not\s+exist\s+in\s+the\s+database", source),
            "Empty-state message present",
        ),
        Case(
            "DS05",
            "Result cards render phrase + set and are clickable",
            has(r"id=\{`search-result-card-\$\{card\.id\}`\}", source)
            and has(r"Set:\s*\{card\.set_name\}", source)
            and has(r"navigate\(`/sets/\$\{card\.set_id\}`\)", source),
            "Result item structure present",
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

    print("Dashboard search UI regression results\n")
    print(row(["ID", "Scenario", "Result", "Details"]))
    print("|-" + "-|-".join("-" * w for w in widths) + "-|")
    for c in cases:
        print(row([c.case_id, c.scenario, "PASS" if c.passed else "FAIL", c.details]))

    return 1 if any(not c.passed for c in cases) else 0


if __name__ == "__main__":
    sys.exit(main())

