"""
Detailed API tests for Mixed Quiz mode.

Run:
    python test_mixed_quiz_api.py

This suite validates:
    - quiz config endpoint and limits
    - start with custom question count
    - immediate feedback + point scoring
    - tolerant typed answer acceptance with warning
    - Leitner impact after quiz answers
    - final summary with words_to_repeat
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from config import settings
from database import SessionLocal
from main import app
from models import Card, QuizQuestion


@dataclass
class CaseResult:
    case_id: str
    scenario: str
    passed: bool
    details: str


class MixedQuizApiRunner:
    def __init__(self) -> None:
        self.results: list[CaseResult] = []
        self.run_tag = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        self.set_name = f"MIXED QUIZ TEST SET {self.run_tag}"

        self.set_id: int | None = None
        self.card_ids: list[int] = []
        self.session_id: int | None = None
        self.total_questions: int = 0
        self.answer_outcomes: list[tuple[int, bool]] = []
        self.warning_seen = False

    def add(self, case_id: str, scenario: str, passed: bool, details: str) -> None:
        self.results.append(
            CaseResult(
                case_id=case_id,
                scenario=scenario,
                passed=bool(passed),
                details=details,
            )
        )

    @staticmethod
    def _print_table(results: list[CaseResult]) -> None:
        headers = ["ID", "Scenario", "Result", "Details"]
        rows = [
            [
                row.case_id,
                row.scenario,
                "PASS" if row.passed else "FAIL",
                row.details,
            ]
            for row in results
        ]
        widths = [len(h) for h in headers]
        for row in rows:
            for index, cell in enumerate(row):
                widths[index] = max(widths[index], len(str(cell)))

        def fmt(row: list[str]) -> str:
            return (
                "| "
                + " | ".join(
                    str(cell).ljust(widths[index])
                    for index, cell in enumerate(row)
                )
                + " |"
            )

        print(fmt(headers))
        print("|-" + "-|-".join("-" * width for width in widths) + "-|")
        for row in rows:
            print(fmt(row))

    @staticmethod
    def _make_typo(text: str) -> str:
        base = (text or "").strip()
        if len(base) < 4:
            return base
        typo_chars = list(base)
        typo_chars[1] = "x" if typo_chars[1].lower() != "x" else "z"
        return "".join(typo_chars)

    def _fetch_questions(self) -> list[QuizQuestion]:
        if self.session_id is None:
            return []
        with SessionLocal() as db:
            return (
                db.query(QuizQuestion)
                .filter(QuizQuestion.session_id == self.session_id)
                .order_by(QuizQuestion.position.asc())
                .all()
            )

    def run(self) -> int:
        previous_key = settings.GEMINI_API_KEY
        # Force deterministic local fallback so question types are predictable.
        settings.GEMINI_API_KEY = ""

        with TestClient(app, raise_server_exceptions=False) as client:
            try:
                self._run_suite(client)
            except Exception as exc:
                self.add("MQX", "Unhandled suite exception", False, str(exc))
            finally:
                self._cleanup(client)
                settings.GEMINI_API_KEY = previous_key

        passed = sum(1 for result in self.results if result.passed)
        failed = len(self.results) - passed

        print("\nMixed Quiz API results")
        print(f"Total: {len(self.results)} | Passed: {passed} | Failed: {failed}\n")
        self._print_table(self.results)

        return 0 if failed == 0 else 1

    def _run_suite(self, client: TestClient) -> None:
        # MQ01 - Create isolated set
        create_set = client.post(
            "/api/sets",
            json={
                "name": self.set_name,
                "description": "Temporary set for Mixed Quiz API validation",
                "color": "#f59e0b",
            },
        )
        created_ok = create_set.status_code == 201
        if created_ok:
            self.set_id = create_set.json()["id"]
        self.add(
            "MQ01",
            "Create isolated set for quiz tests",
            created_ok,
            f"HTTP {create_set.status_code}, set_id={self.set_id}",
        )

        # MQ02 - Seed set with cards
        seed_cards = [
            ("break the ice", "start a friendly conversation", "He told a joke to break the ice."),
            ("on the same page", "understand each other", "We are finally on the same page."),
            ("hit the books", "study hard", "I need to hit the books tonight."),
            ("piece of cake", "very easy", "The test was a piece of cake."),
            ("under the weather", "feeling sick", "I feel under the weather today."),
        ]
        inserted = 0
        if self.set_id is not None:
            for phrase, explanation, example in seed_cards:
                response = client.post(
                    "/api/cards",
                    json={
                        "set_id": self.set_id,
                        "phrase": phrase,
                        "explanation": explanation,
                        "example_sentence": example,
                        "image_url": "",
                    },
                )
                if response.status_code == 201:
                    inserted += 1
                    self.card_ids.append(response.json()["id"])
        self.add(
            "MQ02",
            "Create flashcards for quiz set",
            inserted == len(seed_cards),
            f"created={inserted}/{len(seed_cards)}",
        )

        # MQ03 - Config endpoint
        config = client.get("/api/quiz/config")
        config_body = config.json() if config.status_code == 200 else {}
        config_ok = (
            config.status_code == 200
            and isinstance(config_body.get("max_question_count"), int)
            and config_body.get("max_question_count") >= 5
            and config_body.get("timed_mode_supported") is False
            and config_body.get("language") == "en"
        )
        self.add(
            "MQ03",
            "Fetch Mixed Quiz config (max limit + language + no timed mode)",
            config_ok,
            f"HTTP {config.status_code}, max={config_body.get('max_question_count')}",
        )

        # MQ04 - Reject question_count above max (schema/validation)
        over_limit = client.post(
            "/api/quiz/start",
            json={
                "set_id": self.set_id,
                "question_count": 31,
                "apply_to_leitner": True,
            },
        )
        over_limit_ok = over_limit.status_code in {400, 422}
        self.add(
            "MQ04",
            "Reject quiz start when question_count exceeds max",
            over_limit_ok,
            f"HTTP {over_limit.status_code}",
        )

        # MQ05 - Start quiz with custom question count and Leitner impact
        start = client.post(
            "/api/quiz/start",
            json={
                "set_id": self.set_id,
                "question_count": 8,
                "apply_to_leitner": True,
            },
        )
        start_body = start.json() if start.status_code == 200 else {}
        start_ok = (
            start.status_code == 200
            and start_body.get("total_questions") == 8
            and start_body.get("current_question") is not None
        )
        if start_ok:
            self.session_id = start_body["session_id"]
            self.total_questions = start_body["total_questions"]
        self.add(
            "MQ05",
            "Start Mixed Quiz with custom question_count",
            start_ok,
            f"HTTP {start.status_code}, session_id={self.session_id}, total={self.total_questions}",
        )

        questions = self._fetch_questions()
        questions_ok = (
            bool(questions)
            and len(questions) == self.total_questions
            and all(question.prompt for question in questions)
        )
        self.add(
            "MQ06",
            "Verify generated questions persisted in session",
            questions_ok,
            f"generated={len(questions)}, expected={self.total_questions}",
        )

        # Build deterministic answer plan.
        answer_plan: dict[int, str] = {}
        expected_correct_map: dict[int, bool] = {}
        typo_target_id: int | None = None

        for index, question in enumerate(questions):
            force_wrong = index % 3 == 0

            if (
                typo_target_id is None
                and question.question_type in {"typed_phrase", "cloze_phrase"}
            ):
                typo = self._make_typo(question.correct_answer)
                if typo and typo != question.correct_answer:
                    answer_plan[question.id] = typo
                    expected_correct_map[question.id] = True
                    typo_target_id = question.id
                    continue

            if force_wrong:
                answer_plan[question.id] = "__intentionally_wrong_answer__"
                expected_correct_map[question.id] = False
            else:
                answer_plan[question.id] = question.correct_answer
                expected_correct_map[question.id] = True

        # Snapshot card counters before quiz (for Leitner impact verification).
        baseline_stats: dict[int, tuple[int, int]] = {}
        if self.card_ids:
            with SessionLocal() as db:
                cards = db.query(Card).filter(Card.id.in_(self.card_ids)).all()
                for card in cards:
                    baseline_stats[card.id] = (
                        int(card.times_correct or 0),
                        int(card.times_incorrect or 0),
                    )

        # MQ07 - Complete full answer flow with immediate feedback.
        flow_ok = True
        flow_details = "n/a"
        if self.session_id is not None and start_ok:
            current = start_body["current_question"]
            answered = 0
            while current is not None and answered <= self.total_questions + 2:
                question_id = current["id"]
                response = client.post(
                    f"/api/quiz/{self.session_id}/answer",
                    json={
                        "question_id": question_id,
                        "answer": answer_plan.get(
                            question_id, "__fallback_wrong__"
                        ),
                        "latency_ms": 1234,
                    },
                )
                if response.status_code != 200:
                    flow_ok = False
                    flow_details = f"answer HTTP {response.status_code}"
                    break

                body = response.json()
                if question_id == typo_target_id and body.get("warning"):
                    self.warning_seen = True

                if body.get("is_correct") != expected_correct_map.get(question_id):
                    flow_ok = False
                    flow_details = (
                        "feedback correctness mismatch for question "
                        f"{question_id}"
                    )
                    break

                with SessionLocal() as db:
                    question_row = db.get(QuizQuestion, question_id)
                    if question_row:
                        self.answer_outcomes.append(
                            (question_row.card_id, bool(body.get("is_correct")))
                        )

                answered += 1
                if body.get("session_complete"):
                    current = None
                else:
                    current = body.get("next_question")

            if flow_ok:
                flow_ok = answered == self.total_questions
                flow_details = f"answered={answered}, total={self.total_questions}"

        self.add(
            "MQ07",
            "Complete quiz flow with immediate feedback on each answer",
            flow_ok,
            flow_details,
        )

        # MQ08 - Tolerant typed answer should be accepted with warning.
        self.add(
            "MQ08",
            "Accept near-correct typed answer and return canonical-form warning",
            typo_target_id is not None and self.warning_seen,
            f"typo_question={typo_target_id}, warning_seen={self.warning_seen}",
        )

        # MQ09 - Final results + words to repeat summary.
        results = (
            client.get(f"/api/quiz/{self.session_id}/results")
            if self.session_id is not None
            else None
        )
        results_body = results.json() if results and results.status_code == 200 else {}
        results_ok = (
            results is not None
            and results.status_code == 200
            and results_body.get("finished_at") is not None
            and results_body.get("correct", 0) + results_body.get("incorrect", 0)
            == self.total_questions
            and isinstance(results_body.get("words_to_repeat"), list)
            and len(results_body.get("words_to_repeat")) >= 1
        )
        self.add(
            "MQ09",
            "Fetch final results with points and words_to_repeat summary",
            results_ok,
            f"HTTP {results.status_code if results else 'n/a'}, repeats={len(results_body.get('words_to_repeat', []))}",
        )

        # MQ10 - Leitner/counter impact verification.
        leitner_impact_ok = False
        leitner_details = "n/a"
        if baseline_stats:
            expected_correct = {}
            expected_incorrect = {}
            for card_id, is_correct in self.answer_outcomes:
                if is_correct:
                    expected_correct[card_id] = expected_correct.get(card_id, 0) + 1
                else:
                    expected_incorrect[card_id] = expected_incorrect.get(card_id, 0) + 1

            with SessionLocal() as db:
                cards_after = db.query(Card).filter(Card.id.in_(self.card_ids)).all()
                actual_correct_delta = 0
                actual_incorrect_delta = 0
                for card in cards_after:
                    before_correct, before_incorrect = baseline_stats.get(
                        card.id, (0, 0)
                    )
                    actual_correct_delta += int(card.times_correct or 0) - before_correct
                    actual_incorrect_delta += (
                        int(card.times_incorrect or 0) - before_incorrect
                    )

            expected_total_correct = sum(expected_correct.values())
            expected_total_incorrect = sum(expected_incorrect.values())
            leitner_impact_ok = (
                actual_correct_delta == expected_total_correct
                and actual_incorrect_delta == expected_total_incorrect
                and expected_total_correct > 0
                and expected_total_incorrect > 0
            )
            leitner_details = (
                f"correct_delta={actual_correct_delta}/{expected_total_correct}, "
                f"incorrect_delta={actual_incorrect_delta}/{expected_total_incorrect}"
            )

        self.add(
            "MQ10",
            "Apply quiz outcomes to Leitner/correctness counters",
            leitner_impact_ok,
            leitner_details,
        )

    def _cleanup(self, client: TestClient) -> None:
        if self.set_id is None:
            self.add("MQ11", "Cleanup test set", False, "No set created")
            return

        response = client.delete(f"/api/sets/{self.set_id}")
        self.add(
            "MQ11",
            "Cleanup test set",
            response.status_code == 204,
            f"HTTP {response.status_code}, set_id={self.set_id}",
        )


def main() -> int:
    runner = MixedQuizApiRunner()
    return runner.run()


if __name__ == "__main__":
    sys.exit(main())
