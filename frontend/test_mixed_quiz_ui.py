"""
UI regression checks for Mixed Quiz mode.

Run:
    python test_mixed_quiz_ui.py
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
    learn_setup = (root / "pages" / "LearnSetup.jsx").read_text(encoding="utf-8")
    quiz_session = (root / "pages" / "MixedQuizSession.jsx").read_text(
        encoding="utf-8"
    )
    app = (root / "App.jsx").read_text(encoding="utf-8")
    client = (root / "api" / "client.js").read_text(encoding="utf-8")

    cases = [
        Case(
            "MQUI01",
            "LearnSetup defines Mixed Quiz mode card",
            has(r"key:\s*'mixed_quiz'", learn_setup)
            and has(r"id=\{`mode-\$\{mode\.key\}`\}", learn_setup),
            "Mode metadata and card id pattern present",
        ),
        Case(
            "MQUI02",
            "LearnSetup supports question count input with max limit",
            has(r"id=\"mixed-quiz-question-count-input\"", learn_setup)
            and has(r"max=\{quizConfig\?\.max_question_count\s*\|\|\s*30\}", learn_setup),
            "Question count control present",
        ),
        Case(
            "MQUI03",
            "Frontend API client exposes Mixed Quiz endpoints",
            has(r"getQuizConfig", client)
            and has(r"startQuizSession", client)
            and has(r"submitQuizAnswer", client)
            and has(r"getQuizResults", client),
            "Quiz API methods present",
        ),
        Case(
            "MQUI04",
            "App routing includes quiz session path",
            has(r"path=\"quiz/:sessionId\"", app)
            and has(r"MixedQuizSession", app),
            "Quiz route present",
        ),
        Case(
            "MQUI05",
            "Mixed quiz page renders immediate feedback + warning panel",
            has(r"id=\"mixed-quiz-feedback-panel\"", quiz_session)
            and has(r"feedback\.warning", quiz_session)
            and has(r"Correct answer:", quiz_session),
            "Feedback markup present",
        ),
        Case(
            "MQUI06",
            "Mixed quiz page renders end summary with repeat words",
            has(r"id=\"mixed-quiz-results-score\"", quiz_session)
            and has(r"id=\{`mixed-quiz-repeat-card-\$\{row\.card_id\}`\}", quiz_session),
            "Results + repeat list markup present",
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

    print("Mixed Quiz UI regression results\n")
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
