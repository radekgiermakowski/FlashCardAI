"""
UI regression checks for LearnSession.

Run:
    python test_ui_regression.py

These checks validate fixes for:
  1) Keyboard shortcuts must not interrupt typing in textarea/input.
  2) Card layout must keep stable height to avoid overlap/cutoff content.
  3) Back side keeps translation (explanation) and example sections.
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
    file_path = Path(__file__).resolve().parent / "src" / "pages" / "LearnSession.jsx"
    if not file_path.exists():
        print(f"[FAIL] Missing file: {file_path}")
        return 1

    source = file_path.read_text(encoding="utf-8")
    cases: list[Case] = []

    cases.append(
        Case(
            "UI01",
            "Guard keyboard shortcuts while typing in inputs",
            has(r"const\s+isTypingInInput\s*=\s*\(target\)\s*=>", source)
            and has(r"tag\s*===\s*'INPUT'", source)
            and has(r"tag\s*===\s*'TEXTAREA'", source)
            and has(r"target\.isContentEditable", source),
            "Input/textarea/contentEditable guard present",
        )
    )
    cases.append(
        Case(
            "UI02",
            "Skip global keydown handling when focus is in input",
            has(r"if\s*\(\s*isTypingInInput\(e\.target\)\s*\)\s*return;", source),
            "Global shortcut early return present",
        )
    )
    cases.append(
        Case(
            "UI03",
            "Textarea does not bubble keydown to window shortcuts",
            has(r"onKeyDown=\{\(e\)\s*=>\s*e\.stopPropagation\(\)\}", source),
            "Textarea stopPropagation present",
        )
    )
    cases.append(
        Case(
            "UI04",
            "Card container uses fixed height to avoid overlap",
            has(r"className=\"card-container[^\"\n]*h-\[30rem\][^\"\n]*md:h-\[32rem\]", source)
            and not has(r"min-h-\[28rem\]", source),
            "Fixed height class present, old min-height removed",
        )
    )
    cases.append(
        Case(
            "UI05",
            "Back side renders translation and example blocks",
            has(r"\bExplanation\b", source)
            and has(r"\{currentCard\.explanation\}", source)
            and has(r"\bExample\b", source)
            and has(r"\{currentCard\.example_sentence\}", source),
            "Both explanation and example markup present",
        )
    )
    cases.append(
        Case(
            "UI06",
            "Back side supports optional Polish meaning above explanation",
            has(r"\bPolish meaning\b", source)
            and has(r"\{currentCard\.polish_meaning\}", source),
            "Polish meaning block present",
        )
    )

    widths = [
        max(len("ID"), max(len(c.case_id) for c in cases)),
        max(len("Scenario"), max(len(c.scenario) for c in cases)),
        len("Result"),
        max(len("Details"), max(len(c.details) for c in cases)),
    ]

    def row(values: list[str]) -> str:
        return "| " + " | ".join(v.ljust(widths[i]) for i, v in enumerate(values)) + " |"

    print("UI regression results\n")
    print(row(["ID", "Scenario", "Result", "Details"]))
    print("|-" + "-|-".join("-" * w for w in widths) + "-|")
    for c in cases:
        print(row([c.case_id, c.scenario, "PASS" if c.passed else "FAIL", c.details]))

    failed = [c for c in cases if not c.passed]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
