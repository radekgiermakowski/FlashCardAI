"""
UI regression checks for Random Loop next-subset size controls.

Run:
    python test_random_loop_subset_ui.py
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
    root = Path(__file__).resolve().parent / "src"
    learn_session = (root / "pages" / "LearnSession.jsx").read_text(
        encoding="utf-8"
    )
    client = (root / "api" / "client.js").read_text(encoding="utf-8")

    cases = [
        Case(
            "RLSUI01",
            "Awaiting screen exposes next subset size input",
            has(r"id=\"next-subset-size-input\"", learn_session)
            and has(r"Cards in next subset", learn_session),
            "Input + label present",
        ),
        Case(
            "RLSUI02",
            "Auto next-subset request sends subset_size",
            has(
                r"activateNextSubset\(sessionId,\s*\{\s*subset_size:\s*nextSubsetSize",
                learn_session,
            ),
            "Auto payload contains subset_size",
        ),
        Case(
            "RLSUI03",
            "Manual next-subset request sends card_ids + subset_size",
            has(
                r"activateNextSubset\(sessionId,\s*\{\s*card_ids:\s*selectedPendingIds,\s*subset_size:\s*nextSubsetSize",
                learn_session,
            ),
            "Manual payload contains card_ids and subset_size",
        ),
        Case(
            "RLSUI04",
            "Manual picker selection cap uses nextSubsetSize",
            has(r"prev\.length\s*>=\s*nextSubsetSize", learn_session)
            and has(r"Selected:\s*\{selectedPendingIds\.length\}/\s*\{nextSubsetSize\}", learn_session),
            "Selection limit bound to editable size",
        ),
        Case(
            "RLSUI05",
            "API client exposes activateNextSubset helper",
            has(r"export const activateNextSubset", client)
            and has(r"/learn/\$\{sessionId\}/next-subset", client),
            "Client endpoint available",
        ),
        Case(
            "RLSUI06",
            "Subset size controls allow minimum value 1",
            has(r"Math\.max\(1,\s*Math\.min\(200,\s*parsed\)\)", learn_session)
            and has(r"min=\{1\}", learn_session),
            "Clamp + input min updated to 1",
        ),
    ]

    widths = [
        max(len("ID"), max(len(case.case_id) for case in cases)),
        max(len("Scenario"), max(len(case.scenario) for case in cases)),
        len("Result"),
        max(len("Details"), max(len(case.details) for case in cases)),
    ]

    def row(values: list[str]) -> str:
        return (
            "| "
            + " | ".join(
                value.ljust(widths[index]) for index, value in enumerate(values)
            )
            + " |"
        )

    print("Random Loop next-subset UI regression results\n")
    print(row(["ID", "Scenario", "Result", "Details"]))
    print("|-" + "-|-".join("-" * width for width in widths) + "-|")
    for case in cases:
        print(
            row(
                [
                    case.case_id,
                    case.scenario,
                    "PASS" if case.passed else "FAIL",
                    case.details,
                ]
            )
        )

    return 1 if any(not case.passed for case in cases) else 0


if __name__ == "__main__":
    sys.exit(main())
