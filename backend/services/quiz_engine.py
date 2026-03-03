"""
Core domain logic for Mixed Quiz mode.

Responsibilities:
    - start a quiz session from a set of cards
    - evaluate user answers (MCQ + typed tolerance)
    - compute immediate feedback and scoring
    - optionally update Leitner stats after each quiz answer
    - build final summary with words to repeat
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

from sqlalchemy import or_
from sqlalchemy.orm import Session

from models import Card, FlashcardSet, QuizAnswer, QuizQuestion, QuizSession
from services.ai_quiz import (
    SUPPORTED_QUESTION_TYPES,
    generate_mixed_quiz_questions,
)
from services.learning_engine import LEITNER_INTERVALS

QUIZ_DEFAULT_QUESTION_COUNT = 10
QUIZ_MAX_QUESTION_COUNT = 30

_TYPED_QUESTION_TYPES = {"typed_phrase", "typed_meaning", "cloze_phrase"}


@dataclass
class AnswerEvaluation:
    is_correct: bool
    warning: str
    normalized_answer: str


def get_mixed_quiz_config() -> dict:
    """Return frontend-facing configuration for Mixed Quiz setup."""
    return {
        "max_question_count": QUIZ_MAX_QUESTION_COUNT,
        "default_question_count": QUIZ_DEFAULT_QUESTION_COUNT,
        "supported_question_types": list(SUPPORTED_QUESTION_TYPES),
        "language": "en",
        "timed_mode_supported": False,
    }


def _now_naive_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _normalize_answer(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text or "")
    ascii_text = ascii_text.encode("ascii", "ignore").decode("ascii")
    ascii_text = ascii_text.lower()
    ascii_text = re.sub(r"[^a-z0-9\s]", " ", ascii_text)
    return " ".join(ascii_text.split())


def _load_json_list(raw: str) -> list[str]:
    if not raw:
        return []
    try:
        payload = json.loads(raw)
        if not isinstance(payload, list):
            return []
        return [str(item).strip() for item in payload if str(item).strip()]
    except Exception:
        return []


def _best_similarity(candidate: str, references: list[str]) -> float:
    best = 0.0
    for reference in references:
        ratio = SequenceMatcher(None, candidate, reference).ratio()
        if ratio > best:
            best = ratio
    return best


def _evaluate_question_answer(
    question: QuizQuestion, user_answer: str
) -> AnswerEvaluation:
    raw = (user_answer or "").strip()
    normalized = _normalize_answer(raw)
    normalized_correct = _normalize_answer(question.correct_answer or "")

    accepted_answers = _load_json_list(question.accepted_answers_json)
    if not accepted_answers:
        accepted_answers = [question.correct_answer or ""]

    normalized_accepted: list[str] = []
    for answer in [question.correct_answer, *accepted_answers]:
        normalized_answer = _normalize_answer(answer or "")
        if normalized_answer and normalized_answer not in normalized_accepted:
            normalized_accepted.append(normalized_answer)

    # MCQ answers are strict (option text or option index 1..N).
    if question.question_type.startswith("mcq"):
        options = _load_json_list(question.options_json)
        normalized_selected = normalized

        if raw.isdigit():
            option_index = int(raw) - 1
            if 0 <= option_index < len(options):
                normalized_selected = _normalize_answer(options[option_index])

        return AnswerEvaluation(
            is_correct=normalized_selected == normalized_correct,
            warning="",
            normalized_answer=normalized_selected,
        )

    if normalized in normalized_accepted:
        warning = ""
        if normalized != normalized_correct and normalized_correct:
            warning = (
                "Accepted, but canonical answer form is: "
                f"{question.correct_answer}"
            )
        return AnswerEvaluation(
            is_correct=True, warning=warning, normalized_answer=normalized
        )

    # Typed/cloze tolerance: accept very similar answer but warn user.
    if question.question_type in _TYPED_QUESTION_TYPES and normalized:
        similarity = _best_similarity(normalized, normalized_accepted)
        if similarity >= 0.9:
            return AnswerEvaluation(
                is_correct=True,
                warning=(
                    "Accepted with minor typo, but canonical form is: "
                    f"{question.correct_answer}"
                ),
                normalized_answer=normalized,
            )

    return AnswerEvaluation(
        is_correct=False, warning="", normalized_answer=normalized
    )


def _apply_quiz_result_to_leitner(card: Card, is_correct: bool) -> None:
    """Update card Leitner state and learning counters using quiz outcome."""
    now = _now_naive_utc()
    current_box = max(1, min(5, int(card.leitner_box or 1)))

    if is_correct:
        card.times_correct = int(card.times_correct or 0) + 1
        next_box = min(current_box + 1, 5)
        card.leitner_box = next_box
        interval_days = LEITNER_INTERVALS.get(next_box, 1)
        card.next_review = now + timedelta(days=interval_days)
        return

    card.times_incorrect = int(card.times_incorrect or 0) + 1
    card.leitner_box = 1
    card.next_review = now + timedelta(days=1)


def _serialize_question(
    question: QuizQuestion, total_questions: int
) -> dict:
    return {
        "id": question.id,
        "position": question.position,
        "total_questions": total_questions,
        "card_id": question.card_id,
        "question_type": question.question_type,
        "prompt": question.prompt,
        "options": _load_json_list(question.options_json),
    }


async def start_mixed_quiz_session(
    db: Session,
    set_id: int,
    question_count: int,
    apply_to_leitner: bool,
) -> tuple[QuizSession, dict]:
    """
    Create a new quiz session and generate questions.

    Returns:
        (QuizSession ORM object, first question payload dict)
    """
    flashcard_set = db.get(FlashcardSet, set_id)
    if not flashcard_set:
        raise ValueError("Set not found")

    cards = db.query(Card).filter(Card.set_id == set_id).order_by(Card.id).all()
    if not cards:
        raise ValueError("Cannot start quiz: set has no cards.")

    capped_count = max(1, min(int(question_count), QUIZ_MAX_QUESTION_COUNT))
    generated_questions = await generate_mixed_quiz_questions(cards, capped_count)
    if not generated_questions:
        raise ValueError("Quiz question generation failed.")

    max_points = sum(max(1, int(q.points or 1)) for q in generated_questions)
    session = QuizSession(
        set_id=set_id,
        mode="mixed_quiz",
        total_questions=len(generated_questions),
        correct=0,
        incorrect=0,
        points=0,
        max_points=max_points,
        status="in_progress",
        apply_to_leitner=apply_to_leitner,
        config_json=json.dumps(
            {
                "question_count": len(generated_questions),
                "language": "en",
                "timed_mode_supported": False,
            },
            ensure_ascii=True,
        ),
        started_at=_now_naive_utc(),
    )
    db.add(session)
    db.flush()

    for position, generated in enumerate(generated_questions, start=1):
        question = QuizQuestion(
            session_id=session.id,
            card_id=generated.card_id,
            position=position,
            question_type=generated.question_type,
            prompt=generated.prompt,
            options_json=json.dumps(generated.options, ensure_ascii=True),
            correct_answer=generated.correct_answer,
            accepted_answers_json=json.dumps(
                generated.accepted_answers, ensure_ascii=True
            ),
            feedback=generated.feedback,
            difficulty=max(1, min(5, int(generated.difficulty or 3))),
            points=max(1, int(generated.points or 1)),
            answered=False,
        )
        db.add(question)

    db.commit()
    db.refresh(session)

    first_question = (
        db.query(QuizQuestion)
        .filter(QuizQuestion.session_id == session.id)
        .order_by(QuizQuestion.position.asc())
        .first()
    )
    if not first_question:
        raise ValueError("Quiz session has no generated questions.")

    return session, _serialize_question(first_question, session.total_questions)


def submit_mixed_quiz_answer(
    db: Session,
    session_id: int,
    question_id: int,
    answer: str,
    latency_ms: int | None = None,
) -> dict:
    """Store one answer, return feedback and optional next question."""
    session = db.get(QuizSession, session_id)
    if not session:
        raise ValueError("Quiz session not found")
    if session.status != "in_progress":
        raise ValueError("Quiz session is already finished.")

    question = db.get(QuizQuestion, question_id)
    if not question or question.session_id != session_id:
        raise ValueError("Question not found for this quiz session.")
    if question.answered:
        raise ValueError("Question has already been answered.")

    evaluation = _evaluate_question_answer(question, answer)
    points_awarded = int(question.points or 1) if evaluation.is_correct else 0
    now = _now_naive_utc()

    question.answered = True
    question.user_answer = (answer or "").strip()
    question.is_correct = evaluation.is_correct
    question.answer_warning = evaluation.warning
    question.answered_at = now

    db.add(
        QuizAnswer(
            session_id=session_id,
            question_id=question.id,
            user_answer=(answer or "").strip(),
            normalized_answer=evaluation.normalized_answer,
            is_correct=evaluation.is_correct,
            answer_warning=evaluation.warning,
            points_awarded=points_awarded,
            latency_ms=latency_ms,
            answered_at=now,
        )
    )

    if evaluation.is_correct:
        session.correct += 1
        session.points += points_awarded
    else:
        session.incorrect += 1

    if session.apply_to_leitner:
        card = db.get(Card, question.card_id)
        if card:
            _apply_quiz_result_to_leitner(card, evaluation.is_correct)

    # Session uses autoflush=False, so persist in-memory changes before queries.
    db.flush()

    unanswered_query = db.query(QuizQuestion).filter(
        QuizQuestion.session_id == session_id,
        or_(QuizQuestion.answered.is_(False), QuizQuestion.answered.is_(None)),
    )
    remaining_questions = unanswered_query.count()
    next_question = (
        unanswered_query.order_by(QuizQuestion.position.asc()).first()
        if remaining_questions > 0
        else None
    )

    session_complete = remaining_questions == 0
    if session_complete:
        session.status = "completed"
        session.finished_at = now

    db.commit()
    db.refresh(session)

    return {
        "is_correct": evaluation.is_correct,
        "points_awarded": points_awarded,
        "total_points": session.points,
        "max_points": session.max_points,
        "warning": evaluation.warning,
        "feedback": question.feedback or "Review this card once more.",
        "correct_answer": question.correct_answer,
        "session_complete": session_complete,
        "remaining_questions": remaining_questions,
        "next_question": (
            _serialize_question(next_question, session.total_questions)
            if next_question
            else None
        ),
    }


def get_mixed_quiz_results(db: Session, session_id: int) -> dict:
    """Return final quiz summary with words that should be repeated."""
    session = db.get(QuizSession, session_id)
    if not session:
        raise ValueError("Quiz session not found")

    questions = (
        db.query(QuizQuestion)
        .filter(QuizQuestion.session_id == session_id)
        .order_by(QuizQuestion.position.asc())
        .all()
    )

    if session.status == "in_progress" and questions and all(
        question.answered for question in questions
    ):
        session.status = "completed"
        session.finished_at = _now_naive_utc()
        db.commit()
        db.refresh(session)

    max_points = int(session.max_points or 0)
    if max_points <= 0:
        max_points = sum(int(question.points or 1) for question in questions)

    score = (
        round((float(session.points) / float(max_points)) * 100.0, 1)
        if max_points > 0
        else 0.0
    )

    card_ids = sorted({question.card_id for question in questions})
    cards = (
        db.query(Card).filter(Card.id.in_(card_ids)).all()
        if card_ids
        else []
    )
    phrase_by_card_id = {card.id: card.phrase for card in cards}

    per_card: dict[int, dict[str, int]] = {}
    for question in questions:
        stats = per_card.setdefault(
            question.card_id,
            {"incorrect_count": 0, "attempts": 0},
        )
        stats["attempts"] += 1
        if question.is_correct is False:
            stats["incorrect_count"] += 1

    words_to_repeat = [
        {
            "card_id": card_id,
            "phrase": phrase_by_card_id.get(card_id, ""),
            "incorrect_count": stats["incorrect_count"],
            "attempts": stats["attempts"],
        }
        for card_id, stats in per_card.items()
        if stats["incorrect_count"] > 0
    ]
    words_to_repeat.sort(
        key=lambda item: (
            -item["incorrect_count"],
            -item["attempts"],
            item["phrase"].lower(),
        )
    )

    return {
        "session_id": session.id,
        "set_id": session.set_id,
        "total_questions": session.total_questions,
        "correct": session.correct,
        "incorrect": session.incorrect,
        "points": session.points,
        "max_points": max_points,
        "score": score,
        "started_at": session.started_at,
        "finished_at": session.finished_at,
        "words_to_repeat": words_to_repeat,
    }
