"""
Random Loop 2.0 API regression checks.

Run:
    python test_random_loop_progress_api.py
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from main import app


@dataclass
class Case:
    case_id: str
    scenario: str
    passed: bool
    details: str


def _row(values: list[str], widths: list[int]) -> str:
    return "| " + " | ".join(
        str(values[i]).ljust(widths[i]) for i in range(len(values))
    ) + " |"


def _print_results(cases: list[Case]) -> None:
    headers = ["ID", "Scenario", "Result", "Details"]
    rows = [
        [c.case_id, c.scenario, "PASS" if c.passed else "FAIL", c.details]
        for c in cases
    ]
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))

    print(_row(headers, widths))
    print("|-" + "-|-".join("-" * w for w in widths) + "-|")
    for row in rows:
        print(_row(row, widths))


def _create_test_set(client: TestClient, run_tag: str) -> int:
    rs = client.post(
        "/api/sets",
        json={
            "name": f"RANDOM LOOP 2 TEST {run_tag}",
            "description": "subset + resume test",
            "color": "#22c55e",
        },
    )
    if rs.status_code != 201:
        raise RuntimeError(f"Failed to create set: {rs.status_code} {rs.text}")
    return int(rs.json()["id"])


def _create_cards(client: TestClient, set_id: int, count: int) -> list[int]:
    card_ids: list[int] = []
    for idx in range(1, count + 1):
        rc = client.post(
            "/api/cards",
            json={
                "set_id": set_id,
                "phrase": f"phrase {idx}",
                "polish_meaning": f"znaczenie {idx}",
                "explanation": f"explanation {idx}",
                "example_sentence": f"example {idx}",
                "image_url": "",
            },
        )
        if rc.status_code != 201:
            raise RuntimeError(f"Failed to create card {idx}: {rc.status_code} {rc.text}")
        card_ids.append(int(rc.json()["id"]))
    return card_ids


def main() -> int:
    run_tag = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    cases: list[Case] = []
    set_id: int | None = None
    session_id: int | None = None
    current_card: dict | None = None
    pending_sample: list[int] = []

    with TestClient(app, raise_server_exceptions=False) as client:
        try:
            set_id = _create_test_set(client, run_tag)
            _create_cards(client, set_id, count=12)
            cases.append(Case("RL01", "Create set + cards", True, f"set_id={set_id}, cards=12"))

            r_start = client.post(
                "/api/learn/start",
                json={
                    "set_id": set_id,
                    "mode": "random_loop",
                    "subset_size": 1,
                    "resume_if_exists": True,
                },
            )
            ok = (
                r_start.status_code == 200
                and r_start.json().get("first_card") is not None
                and r_start.json().get("subset_size") == 1
            )
            session_id = r_start.json().get("session_id") if ok else None
            current_card = r_start.json().get("first_card") if ok else None
            cases.append(
                Case(
                    "RL02",
                    "Start Random Loop progress session with subset_size=1",
                    ok,
                    f"HTTP {r_start.status_code}, session_id={session_id}, subset_size={r_start.json().get('subset_size') if r_start.status_code == 200 else 'n/a'}",
                )
            )
            if not ok:
                raise RuntimeError("Cannot continue without active session.")

            r_resume = client.post(
                "/api/learn/start",
                json={
                    "set_id": set_id,
                    "mode": "random_loop",
                    "resume_if_exists": True,
                },
            )
            same_session = (
                r_resume.status_code == 200
                and r_resume.json().get("session_id") == session_id
                and r_resume.json().get("progress_id") == r_start.json().get("progress_id")
            )
            cases.append(
                Case(
                    "RL03",
                    "Resume #1 returns the same session/progress",
                    same_session,
                    f"HTTP {r_resume.status_code}, resumed_session={r_resume.json().get('session_id')}",
                )
            )

            awaiting = False
            answers = 0
            while current_card and not awaiting and answers < 20:
                ra = client.post(
                    f"/api/learn/{session_id}/answer",
                    json={"card_id": current_card["id"], "correct": True},
                )
                if ra.status_code != 200:
                    break
                body = ra.json()
                current_card = body.get("next_card")
                awaiting = bool(body.get("awaiting_next_subset"))
                answers += 1

            cases.append(
                Case(
                    "RL04",
                    "Subset completes and waits for next subset",
                    awaiting,
                    f"answers={answers}, awaiting={awaiting}",
                )
            )

            r_resume_2 = client.post(
                "/api/learn/start",
                json={
                    "set_id": set_id,
                    "mode": "random_loop",
                    "resume_if_exists": True,
                    "subset_size": 1,
                },
            )
            same_session_2 = (
                r_resume_2.status_code == 200
                and r_resume_2.json().get("session_id") == session_id
                and r_resume_2.json().get("progress_id") == r_start.json().get("progress_id")
                and r_resume_2.json().get("first_card") is not None
                and r_resume_2.json().get("subset_size") == 1
            )
            current_card = r_resume_2.json().get("first_card") if same_session_2 else None
            cases.append(
                Case(
                    "RL05",
                    "Resume #2 restores same progress and continues learning",
                    same_session_2,
                    f"HTTP {r_resume_2.status_code}, first_card={'yes' if (r_resume_2.status_code == 200 and r_resume_2.json().get('first_card')) else 'no'}",
                )
            )

            r_pending = client.get(
                f"/api/learn/{session_id}/pending-cards",
                params={"offset": 0, "limit": 20},
            )
            pending_ok = r_pending.status_code == 200 and r_pending.json().get("total", 0) > 0
            pending_items = r_pending.json().get("items", []) if pending_ok else []
            pending_sample = [item["card_id"] for item in pending_items[:2]]
            cases.append(
                Case(
                    "RL06",
                    "Pending cards endpoint works",
                    pending_ok,
                    f"HTTP {r_pending.status_code}, total={r_pending.json().get('total') if r_pending.status_code == 200 else 'n/a'}",
                )
            )

            awaiting_before_auto = False
            guard_before_auto = 0
            while current_card and not awaiting_before_auto and guard_before_auto < 20:
                guard_before_auto += 1
                ra = client.post(
                    f"/api/learn/{session_id}/answer",
                    json={"card_id": current_card["id"], "correct": True},
                )
                if ra.status_code != 200:
                    break
                body = ra.json()
                current_card = body.get("next_card")
                awaiting_before_auto = bool(body.get("awaiting_next_subset"))

            r_auto_resize = client.post(
                f"/api/learn/{session_id}/next-subset",
                json={"subset_size": 6},
            )
            auto_resize_ok = (
                r_auto_resize.status_code == 200
                and r_auto_resize.json().get("current_card") is not None
                and r_auto_resize.json().get("subset_cards_total", 0) == 6
                and r_auto_resize.json().get("subset_size") == 6
            )
            current_card = r_auto_resize.json().get("current_card") if auto_resize_ok else None
            cases.append(
                Case(
                    "RL07",
                    "Auto next-subset accepts custom subset_size",
                    auto_resize_ok,
                    f"HTTP {r_auto_resize.status_code}, subset_total={r_auto_resize.json().get('subset_cards_total') if r_auto_resize.status_code == 200 else 'n/a'}",
                )
            )

            r_resume_3 = client.post(
                "/api/learn/start",
                json={
                    "set_id": set_id,
                    "mode": "random_loop",
                    "resume_if_exists": True,
                    "subset_size": 6,
                },
            )
            same_session_3 = (
                r_resume_3.status_code == 200
                and r_resume_3.json().get("session_id") == session_id
                and r_resume_3.json().get("progress_id") == r_start.json().get("progress_id")
                and r_resume_3.json().get("first_card") is not None
                and r_resume_3.json().get("subset_size") == 6
            )
            cases.append(
                Case(
                    "RL08",
                    "Resume #3 restores active subset card",
                    same_session_3,
                    f"HTTP {r_resume_3.status_code}, first_card={'yes' if (r_resume_3.status_code == 200 and r_resume_3.json().get('first_card')) else 'no'}",
                )
            )

            awaiting_after_second = False
            guard_second = 0
            while current_card and not awaiting_after_second and guard_second < 50:
                guard_second += 1
                ra = client.post(
                    f"/api/learn/{session_id}/answer",
                    json={"card_id": current_card["id"], "correct": True},
                )
                if ra.status_code != 200:
                    break
                body = ra.json()
                current_card = body.get("next_card")
                awaiting_after_second = bool(body.get("awaiting_next_subset"))

            cases.append(
                Case(
                    "RL09",
                    "Custom-sized subset completes and returns to awaiting state",
                    awaiting_after_second,
                    f"guard={guard_second}, awaiting={awaiting_after_second}",
                )
            )

            r_pending_after_resize = client.get(
                f"/api/learn/{session_id}/pending-cards",
                params={"offset": 0, "limit": 20},
            )
            pending_after_resize_ok = (
                r_pending_after_resize.status_code == 200
                and r_pending_after_resize.json().get("subset_size") == 6
                and r_pending_after_resize.json().get("total", 0) > 0
            )
            pending_items_after_resize = (
                r_pending_after_resize.json().get("items", [])
                if pending_after_resize_ok
                else []
            )
            pending_sample = [
                item["card_id"] for item in pending_items_after_resize[:1]
            ]
            cases.append(
                Case(
                    "RL10",
                    "Pending cards reflect updated subset_size",
                    pending_after_resize_ok,
                    f"HTTP {r_pending_after_resize.status_code}, subset_size={r_pending_after_resize.json().get('subset_size') if r_pending_after_resize.status_code == 200 else 'n/a'}",
                )
            )

            r_manual = client.post(
                f"/api/learn/{session_id}/next-subset",
                json={"card_ids": pending_sample, "subset_size": 1},
            )
            manual_ok = (
                r_manual.status_code == 200
                and r_manual.json().get("current_card") is not None
                and r_manual.json().get("subset_cards_total", 0) == len(pending_sample)
                and r_manual.json().get("subset_size") == 1
            )
            current_card = r_manual.json().get("current_card") if manual_ok else None
            cases.append(
                Case(
                    "RL11",
                    "Manual next-subset updates subset_size and starts subset",
                    manual_ok,
                    f"HTTP {r_manual.status_code}, subset_total={r_manual.json().get('subset_cards_total') if r_manual.status_code == 200 else 'n/a'}",
                )
            )

            r_invalid_subset = client.post(
                f"/api/learn/{session_id}/next-subset",
                json={"subset_size": 0},
            )
            invalid_subset_ok = r_invalid_subset.status_code == 422
            cases.append(
                Case(
                    "RL12",
                    "Reject invalid next-subset size outside allowed range",
                    invalid_subset_ok,
                    f"HTTP {r_invalid_subset.status_code}",
                )
            )

            completed = False
            guard = 0
            while not completed and guard < 200:
                guard += 1
                if current_card is None:
                    rn = client.post(f"/api/learn/{session_id}/next-subset", json={})
                    if rn.status_code != 200:
                        break
                    state = rn.json()
                    current_card = state.get("current_card")
                    completed = bool(state.get("session_complete"))
                    continue

                ra = client.post(
                    f"/api/learn/{session_id}/answer",
                    json={"card_id": current_card["id"], "correct": True},
                )
                if ra.status_code != 200:
                    break
                body = ra.json()
                current_card = body.get("next_card")
                completed = bool(body.get("session_complete"))

            cases.append(
                Case(
                    "RL13",
                    "Complete full Random Loop plan across subsets",
                    completed,
                    f"guard={guard}, completed={completed}",
                )
            )

            rr = client.get(f"/api/learn/{session_id}/results")
            results_ok = rr.status_code == 200 and rr.json().get("finished_at") is not None
            cases.append(
                Case(
                    "RL14",
                    "Results endpoint shows finished session",
                    results_ok,
                    f"HTTP {rr.status_code}, finished_at={rr.json().get('finished_at') if rr.status_code == 200 else 'n/a'}",
                )
            )
        except Exception as exc:
            cases.append(Case("RLX", "Unhandled exception", False, str(exc)))
        finally:
            if set_id is not None:
                client.delete(f"/api/sets/{set_id}")

    print("Random Loop 2.0 regression results\n")
    _print_results(cases)
    failed = any(not c.passed for c in cases)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
