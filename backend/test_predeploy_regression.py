"""
Pre-deployment regression test suite for AI Flashcards.

Run:
    python test_predeploy_regression.py

What it validates on an isolated temporary set:
    - Set creation and retrieval
    - Card creation, update, and deletion
    - Learning flow in Leitner mode
    - Learning flow in Random Loop mode
    - Cleanup and data-integrity check

Exit code:
    0 -> all tests passed
    1 -> at least one test failed
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from main import app


@dataclass
class CaseResult:
    case_id: str
    scenario: str
    passed: bool
    details: str


class PredeployRegressionRunner:
    def __init__(self) -> None:
        self.results: list[CaseResult] = []
        self.run_tag = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        self.set_name = f"PRE-DEPLOY TEST SET {self.run_tag}"

        self.created_set_id: int | None = None
        self.created_card_ids: list[int] = []
        self.leitner_session_id: int | None = None
        self.random_session_id: int | None = None
        self.quiz_session_id: int | None = None
        self.baseline_ids: set[int] = set()

    def add(self, case_id: str, scenario: str, passed: bool, details: str = "") -> None:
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
                r.case_id,
                r.scenario,
                "PASS" if r.passed else "FAIL",
                r.details,
            ]
            for r in results
        ]

        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(str(cell)))

        def fmt(row: list[str]) -> str:
            return "| " + " | ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(row)) + " |"

        sep = "|-" + "-|-".join("-" * w for w in widths) + "-|"

        print(fmt(headers))
        print(sep)
        for row in rows:
            print(fmt(row))

    def run(self) -> int:
        with TestClient(app, raise_server_exceptions=False) as client:
            try:
                self._run_suite(client)
            except Exception as exc:  # defensive, still clean up
                self.add("TX", "Unhandled exception during suite", False, str(exc))
            finally:
                self._cleanup_and_integrity_check(client)

        passed = sum(1 for r in self.results if r.passed)
        failed = len(self.results) - passed

        print("\nPre-deployment regression results")
        print(f"Total: {len(self.results)} | Passed: {passed} | Failed: {failed}\n")
        self._print_table(self.results)

        return 0 if failed == 0 else 1

    def _run_suite(self, c: TestClient) -> None:
        # T01 - Baseline snapshot
        baseline = c.get("/api/sets")
        baseline_ok = baseline.status_code == 200 and isinstance(baseline.json(), list)
        self.baseline_ids = set(s["id"] for s in baseline.json()) if baseline_ok else set()
        self.add(
            "T01",
            "Baseline snapshot existing sets",
            baseline_ok,
            f"HTTP {baseline.status_code}, sets={len(self.baseline_ids)}",
        )

        # T02 - Health
        r = c.get("/api/health")
        self.add("T02", "API health check", r.status_code == 200 and r.json().get("status") == "ok", f"HTTP {r.status_code}")

        # T03 - Create isolated test set
        r = c.post(
            "/api/sets",
            json={
                "name": self.set_name,
                "description": "Temporary set for pre-deployment validation",
                "color": "#0ea5e9",
            },
        )
        ok = r.status_code == 201
        if ok:
            self.created_set_id = r.json()["id"]
        self.add("T03", "Create isolated test set", ok, f"HTTP {r.status_code}, set_id={self.created_set_id}")

        # T04 - Create cards
        phrases = [
            ("break the ice", "to start a friendly conversation", "He told a joke to break the ice."),
            ("on the same page", "to understand each other", "We are finally on the same page now."),
            ("hit the books", "to start studying hard", "I need to hit the books before the exam."),
            ("piece of cake", "something very easy", "The quiz was a piece of cake."),
            ("under the weather", "feeling a bit sick", "I am under the weather today."),
        ]
        created = 0
        if self.created_set_id is not None:
            for idx, (phrase, explanation, example) in enumerate(phrases):
                payload = {
                    "set_id": self.created_set_id,
                    "phrase": phrase,
                    "explanation": explanation,
                    "example_sentence": example,
                    "image_url": "",
                }
                if idx == 0:
                    payload["polish_meaning"] = "przelamac lody"
                rr = c.post(
                    "/api/cards",
                    json=payload,
                )
                if rr.status_code == 201:
                    created += 1
                    self.created_card_ids.append(rr.json()["id"])
        self.add("T04", "Create flashcards in test set", created == len(phrases), f"created={created}/{len(phrases)}")

        # T05 - Verify count
        if self.created_set_id is not None:
            r = c.get(f"/api/sets/{self.created_set_id}")
            ok = r.status_code == 200 and len(r.json().get("cards", [])) == len(phrases)
            self.add("T05", "Verify card count after creation", ok, f"HTTP {r.status_code}, cards={len(r.json().get('cards', [])) if r.status_code == 200 else 'n/a'}")
        else:
            self.add("T05", "Verify card count after creation", False, "No created set")

        # T05A - Verify Polish meaning persistence
        if self.created_set_id is not None:
            r = c.get(f"/api/sets/{self.created_set_id}")
            ok = False
            if r.status_code == 200:
                cards = r.json().get("cards", [])
                for card in cards:
                    if card.get("phrase") == "break the ice":
                        ok = bool(card.get("polish_meaning"))
                        break
            self.add(
                "T05A",
                "Verify optional Polish meaning is saved on flashcard",
                ok,
                f"HTTP {r.status_code}",
            )
        else:
            self.add(
                "T05A",
                "Verify optional Polish meaning is saved on flashcard",
                False,
                "No created set",
            )

        # T06 - Update one card
        target_card_id = self.created_card_ids[0] if self.created_card_ids else None
        updated_phrase = "break the ice (updated)"
        updated_explanation = "to start conversation and reduce tension"
        updated_example = "She smiled first to break the ice at the meeting."
        if target_card_id is not None:
            r = c.put(
                f"/api/cards/{target_card_id}",
                json={
                    "phrase": updated_phrase,
                    "explanation": updated_explanation,
                    "example_sentence": updated_example,
                },
            )
            ok = r.status_code == 200 and r.json().get("phrase") == updated_phrase
            self.add("T06", "Modify flashcard text (phrase/explanation/example)", ok, f"HTTP {r.status_code}")
        else:
            self.add("T06", "Modify flashcard text (phrase/explanation/example)", False, "No created card")

        # T07 - Verify update persisted
        if self.created_set_id is not None and target_card_id is not None:
            r = c.get(f"/api/sets/{self.created_set_id}")
            ok = False
            if r.status_code == 200:
                cards = {card["id"]: card for card in r.json().get("cards", [])}
                card = cards.get(target_card_id)
                ok = bool(card) and card.get("phrase") == updated_phrase and card.get("example_sentence") == updated_example
            self.add("T07", "Verify modified text persisted", ok, f"HTTP {r.status_code}")
        else:
            self.add("T07", "Verify modified text persisted", False, "Missing set/card")

        # T08 - Delete one card
        delete_card_id = self.created_card_ids[-1] if self.created_card_ids else None
        if delete_card_id is not None:
            r = c.delete(f"/api/cards/{delete_card_id}")
            ok = r.status_code == 204
            if ok:
                self.created_card_ids = [cid for cid in self.created_card_ids if cid != delete_card_id]
            self.add("T08", "Delete one flashcard", ok, f"HTTP {r.status_code}")
        else:
            self.add("T08", "Delete one flashcard", False, "No created card")

        # T09 - Verify removal
        if self.created_set_id is not None:
            r = c.get(f"/api/sets/{self.created_set_id}")
            ok = r.status_code == 200 and len(r.json().get("cards", [])) == len(phrases) - 1
            self.add("T09", "Verify card removal in set detail", ok, f"HTTP {r.status_code}, cards={len(r.json().get('cards', [])) if r.status_code == 200 else 'n/a'}")
        else:
            self.add("T09", "Verify card removal in set detail", False, "No created set")

        # T09A - Search existing phrase across all sets
        r = c.get("/api/cards/search", params={"q": "break the ice"})
        body = r.json() if r.status_code == 200 else []
        found = (
            r.status_code == 200
            and isinstance(body, list)
            and any("break the ice" in row.get("phrase", "").lower() for row in body)
            and any(row.get("set_id") == self.created_set_id for row in body)
        )
        self.add(
            "T09A",
            "Search returns existing flashcard across all sets",
            found,
            f"HTTP {r.status_code}, matches={len(body) if r.status_code == 200 else 'n/a'}",
        )

        # T09B - Search non-existing phrase
        r = c.get("/api/cards/search", params={"q": "phrase-not-in-db-xyz"})
        body = r.json() if r.status_code == 200 else None
        ok = r.status_code == 200 and isinstance(body, list) and len(body) == 0
        self.add(
            "T09B",
            "Search returns empty list for non-existing flashcard",
            ok,
            f"HTTP {r.status_code}, matches={len(body) if isinstance(body, list) else 'n/a'}",
        )

        # T10 - Leitner schedule endpoint before any Leitner session
        if self.created_set_id is not None:
            r = c.get(f"/api/learn/sets/{self.created_set_id}/leitner-schedule")
            body = r.json() if r.status_code == 200 else {}
            ok = (
                r.status_code == 200
                and body.get("set_id") == self.created_set_id
                and body.get("last_studied_at") is None
                and "next_recommended_at" in body
            )
            self.add(
                "T10",
                "Get Leitner schedule hints before first Leitner session",
                ok,
                f"HTTP {r.status_code}, next={body.get('next_recommended_at') if r.status_code == 200 else 'n/a'}",
            )
        else:
            self.add(
                "T10",
                "Get Leitner schedule hints before first Leitner session",
                False,
                "No created set",
            )

        # T11 - Start Leitner+
        if self.created_set_id is not None:
            r = c.post(
                "/api/learn/start",
                json={
                    "set_id": self.created_set_id,
                    "mode": "leitner",
                    "max_new_cards": 3,
                },
            )
            ok = r.status_code == 200 and r.json().get("first_card") is not None
            total = r.json().get("total_cards", 0) if ok else 0
            if ok:
                self.leitner_session_id = r.json()["session_id"]
            self.add(
                "T11",
                "Start learning session (Leitner+ mode)",
                ok and total <= 3,
                f"HTTP {r.status_code}, session_id={self.leitner_session_id}, total={total}",
            )
        else:
            self.add("T11", "Start learning session (Leitner+ mode)", False, "No created set")
            total = 0
            r = None

        # T12 - Complete Leitner+ flow using full rating scale
        leitner_answered = 0
        leitner_again = 0
        leitner_ok = False
        if self.leitner_session_id is not None and r is not None:
            current = r.json()["first_card"]
            total = r.json().get("total_cards", 0)
            ratings_cycle = ["again", "hard", "good", "easy"]
            while current is not None and leitner_answered <= (total * 6) + 10:
                rating = ratings_cycle[leitner_answered % len(ratings_cycle)]
                if rating == "again":
                    leitner_again += 1
                rr = c.post(
                    f"/api/learn/{self.leitner_session_id}/answer",
                    json={"card_id": current["id"], "rating": rating},
                )
                if rr.status_code != 200:
                    break
                body = rr.json()
                leitner_answered += 1
                current = body.get("next_card")
                if body.get("session_complete"):
                    current = None
            leitner_ok = leitner_answered >= total and leitner_again >= 1
            self.add(
                "T12",
                "Complete learning flow in Leitner+ mode (ratings + relearning)",
                leitner_ok,
                f"answered={leitner_answered}, total={total}, again={leitner_again}",
            )
        else:
            self.add("T12", "Complete learning flow in Leitner+ mode (ratings + relearning)", False, "Leitner session did not start")

        # T13 - Validate Leitner+ results
        if self.leitner_session_id is not None:
            rr = c.get(f"/api/learn/{self.leitner_session_id}/results")
            ok = (
                rr.status_code == 200
                and rr.json().get("finished_at") is not None
                and rr.json().get("correct", 0) + rr.json().get("incorrect", 0) == leitner_answered
            )
            self.add("T13", "Validate Leitner+ session results", ok, f"HTTP {rr.status_code}, score={rr.json().get('score') if rr.status_code == 200 else 'n/a'}")
        else:
            self.add("T13", "Validate Leitner+ session results", False, "No Leitner session")

        # T14 - Validate Leitner schedule after session
        if self.created_set_id is not None:
            rr = c.get(f"/api/learn/sets/{self.created_set_id}/leitner-schedule")
            body = rr.json() if rr.status_code == 200 else {}
            ok = (
                rr.status_code == 200
                and body.get("set_id") == self.created_set_id
                and body.get("last_studied_at") is not None
                and body.get("next_recommended_at") is not None
            )
            self.add(
                "T14",
                "Validate Leitner schedule hints after completed session",
                ok,
                f"HTTP {rr.status_code}, last={body.get('last_studied_at') if rr.status_code == 200 else 'n/a'}",
            )
        else:
            self.add(
                "T14",
                "Validate Leitner schedule hints after completed session",
                False,
                "No created set",
            )

        # T15 - Start Random Loop
        if self.created_set_id is not None:
            r = c.post("/api/learn/start", json={"set_id": self.created_set_id, "mode": "random_loop"})
            ok = r.status_code == 200 and r.json().get("first_card") is not None
            total = r.json().get("total_cards", 0) if ok else 0
            if ok:
                self.random_session_id = r.json()["session_id"]
            self.add("T15", "Start learning session (Random Loop mode)", ok, f"HTTP {r.status_code}, session_id={self.random_session_id}, total={total}")
        else:
            self.add("T15", "Start learning session (Random Loop mode)", False, "No created set")
            r = None
            total = 0

        # T16 - Complete Random Loop flow
        random_answered = 0
        random_wrong = 0
        random_ok = False
        if self.random_session_id is not None and r is not None:
            current = r.json()["first_card"]
            total = r.json().get("total_cards", 0)
            while current is not None and random_answered <= total * 4:
                is_correct = random_answered >= 2  # force repeats early
                if not is_correct:
                    random_wrong += 1
                rr = c.post(
                    f"/api/learn/{self.random_session_id}/answer",
                    json={"card_id": current["id"], "correct": is_correct},
                )
                if rr.status_code != 200:
                    break
                body = rr.json()
                random_answered += 1
                current = body.get("next_card")
                if body.get("session_complete"):
                    current = None
            random_ok = random_answered > total
            self.add("T16", "Complete learning flow in Random Loop mode (with repeats)", random_ok, f"answered={random_answered}, total={total}, wrong={random_wrong}")
        else:
            self.add("T16", "Complete learning flow in Random Loop mode (with repeats)", False, "Random Loop session did not start")

        # T17 - Validate Random Loop results
        if self.random_session_id is not None:
            rr = c.get(f"/api/learn/{self.random_session_id}/results")
            ok = (
                rr.status_code == 200
                and rr.json().get("finished_at") is not None
                and rr.json().get("correct", 0) + rr.json().get("incorrect", 0) == random_answered
            )
            self.add("T17", "Validate Random Loop session results", ok, f"HTTP {rr.status_code}, score={rr.json().get('score') if rr.status_code == 200 else 'n/a'}")
        else:
            self.add("T17", "Validate Random Loop session results", False, "No Random Loop session")

        # T17A - Mixed Quiz config endpoint
        rr = c.get("/api/quiz/config")
        body = rr.json() if rr.status_code == 200 else {}
        config_ok = (
            rr.status_code == 200
            and isinstance(body.get("max_question_count"), int)
            and body.get("timed_mode_supported") is False
            and body.get("language") == "en"
        )
        self.add(
            "T17A",
            "Get Mixed Quiz configuration (max question count + language)",
            config_ok,
            f"HTTP {rr.status_code}, max={body.get('max_question_count') if rr.status_code == 200 else 'n/a'}",
        )

        # T17B - Start Mixed Quiz with custom question count
        if self.created_set_id is not None:
            rr = c.post(
                "/api/quiz/start",
                json={
                    "set_id": self.created_set_id,
                    "question_count": 6,
                    "apply_to_leitner": True,
                },
            )
            body = rr.json() if rr.status_code == 200 else {}
            quiz_ok = (
                rr.status_code == 200
                and body.get("current_question") is not None
                and body.get("total_questions") == 6
            )
            if quiz_ok:
                self.quiz_session_id = body.get("session_id")
            self.add(
                "T17B",
                "Start Mixed Quiz session with selected question count",
                quiz_ok,
                f"HTTP {rr.status_code}, session_id={self.quiz_session_id}, total={body.get('total_questions') if rr.status_code == 200 else 'n/a'}",
            )
        else:
            self.add(
                "T17B",
                "Start Mixed Quiz session with selected question count",
                False,
                "No created set",
            )
            rr = None

        # T17C - Complete Mixed Quiz flow with immediate feedback
        quiz_answered = 0
        quiz_complete_ok = False
        if self.quiz_session_id is not None and rr is not None and rr.status_code == 200:
            current = rr.json().get("current_question")
            total = rr.json().get("total_questions", 0)
            while current is not None and quiz_answered <= total + 3:
                options = current.get("options", [])
                if options:
                    answer = options[0]
                else:
                    answer = "temporary typed answer"
                ar = c.post(
                    f"/api/quiz/{self.quiz_session_id}/answer",
                    json={
                        "question_id": current["id"],
                        "answer": answer,
                        "latency_ms": 850,
                    },
                )
                if ar.status_code != 200:
                    break
                body = ar.json()
                quiz_answered += 1
                if body.get("session_complete"):
                    current = None
                else:
                    current = body.get("next_question")
            quiz_complete_ok = quiz_answered == total
            self.add(
                "T17C",
                "Complete Mixed Quiz answer flow (immediate feedback each step)",
                quiz_complete_ok,
                f"answered={quiz_answered}, total={total}",
            )
        else:
            self.add(
                "T17C",
                "Complete Mixed Quiz answer flow (immediate feedback each step)",
                False,
                "Mixed Quiz session did not start",
            )

        # T17D - Validate Mixed Quiz final results and repeat recommendations
        if self.quiz_session_id is not None:
            rr = c.get(f"/api/quiz/{self.quiz_session_id}/results")
            body = rr.json() if rr.status_code == 200 else {}
            results_ok = (
                rr.status_code == 200
                and body.get("finished_at") is not None
                and body.get("correct", 0) + body.get("incorrect", 0) == quiz_answered
                and isinstance(body.get("words_to_repeat"), list)
            )
            self.add(
                "T17D",
                "Validate Mixed Quiz results (score + words_to_repeat)",
                results_ok,
                f"HTTP {rr.status_code}, repeats={len(body.get('words_to_repeat', [])) if rr.status_code == 200 else 'n/a'}",
            )
        else:
            self.add(
                "T17D",
                "Validate Mixed Quiz results (score + words_to_repeat)",
                False,
                "No Mixed Quiz session",
            )

    def _cleanup_and_integrity_check(self, c: TestClient) -> None:
        # T18 - cleanup test set
        if self.created_set_id is not None:
            rr = c.delete(f"/api/sets/{self.created_set_id}")
            ok = rr.status_code == 204
            self.add("T18", "Cleanup: remove test set", ok, f"HTTP {rr.status_code}, set_id={self.created_set_id}")
        else:
            self.add("T18", "Cleanup: remove test set", False, "No test set was created")

        # T19 - ensure original sets still present
        after = c.get("/api/sets")
        after_ok = after.status_code == 200 and isinstance(after.json(), list)
        after_ids = set(s["id"] for s in after.json()) if after_ok else set()
        integrity_ok = after_ok and self.baseline_ids.issubset(after_ids)
        self.add("T19", "Integrity: existing sets unaffected", integrity_ok, f"baseline={len(self.baseline_ids)}, after={len(after_ids)}")


def main() -> int:
    runner = PredeployRegressionRunner()
    return runner.run()


if __name__ == "__main__":
    sys.exit(main())
