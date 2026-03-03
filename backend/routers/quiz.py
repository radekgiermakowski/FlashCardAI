"""
Mixed Quiz API router.

Endpoints:
    - quiz configuration
    - start quiz session
    - submit answer with immediate feedback
    - fetch final quiz results
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from schemas import (
    QuizAnswerRequest,
    QuizAnswerResponse,
    QuizConfigResponse,
    QuizResultsResponse,
    QuizStartRequest,
    QuizStartResponse,
)
from services.quiz_engine import (
    get_mixed_quiz_config,
    get_mixed_quiz_results,
    start_mixed_quiz_session,
    submit_mixed_quiz_answer,
)

router = APIRouter(prefix="/api/quiz", tags=["Mixed Quiz"])


def _raise_for_value_error(exc: ValueError) -> None:
    detail = str(exc)
    status_code = 400
    if "not found" in detail.lower():
        status_code = 404
    raise HTTPException(status_code=status_code, detail=detail) from exc


@router.get("/config", response_model=QuizConfigResponse)
def get_quiz_config():
    """Return Mixed Quiz configuration (limits and capabilities)."""
    return QuizConfigResponse(**get_mixed_quiz_config())


@router.post("/start", response_model=QuizStartResponse)
async def start_quiz(
    data: QuizStartRequest, db: Session = Depends(get_db)
):
    """Create a new Mixed Quiz session for a given set."""
    try:
        session, first_question = await start_mixed_quiz_session(
            db=db,
            set_id=data.set_id,
            question_count=data.question_count,
            apply_to_leitner=data.apply_to_leitner,
        )
    except ValueError as exc:
        _raise_for_value_error(exc)

    return QuizStartResponse(
        session_id=session.id,
        total_questions=session.total_questions,
        points=session.points,
        max_points=session.max_points,
        current_question=first_question,
    )


@router.post("/{session_id}/answer", response_model=QuizAnswerResponse)
def submit_quiz_answer(
    session_id: int,
    data: QuizAnswerRequest,
    db: Session = Depends(get_db),
):
    """Submit answer for one quiz question and get immediate feedback."""
    try:
        result = submit_mixed_quiz_answer(
            db=db,
            session_id=session_id,
            question_id=data.question_id,
            answer=data.answer,
            latency_ms=data.latency_ms,
        )
    except ValueError as exc:
        _raise_for_value_error(exc)

    return QuizAnswerResponse(**result)


@router.get("/{session_id}/results", response_model=QuizResultsResponse)
def get_quiz_results(session_id: int, db: Session = Depends(get_db)):
    """Get final Mixed Quiz results and repeat recommendations."""
    try:
        result = get_mixed_quiz_results(db=db, session_id=session_id)
    except ValueError as exc:
        _raise_for_value_error(exc)

    return QuizResultsResponse(**result)
