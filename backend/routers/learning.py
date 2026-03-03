"""
Learning session router.

Manages:
  - Leitner sessions (in-memory runtime queue)
  - Random Loop 2.0 sessions (persistent DB-backed progress)
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from models import Card, FlashcardSet, LearningSession
from schemas import (
    AnswerRequest,
    AnswerResponse,
    LeitnerScheduleResponse,
    LearningCardResponse,
    NextSubsetRequest,
    PendingCardsResponse,
    SessionResultsResponse,
    SessionStartRequest,
    SessionStartResponse,
    SessionStateResponse,
    SetLearningProgressResponse,
)
from services.learning_engine import (
    finish_session,
    get_active_session,
    start_session,
)
from services.random_loop_progress import (
    RANDOM_LOOP_MODE,
    activate_next_subset_for_session,
    get_random_loop_state,
    get_set_progress,
    list_pending_cards,
    start_or_resume_random_loop_session,
    submit_random_loop_answer,
)

router = APIRouter(prefix="/api/learn", tags=["Learning"])


@router.get(
    "/sets/{set_id}/leitner-schedule", response_model=LeitnerScheduleResponse
)
def get_leitner_schedule(set_id: int, db: Session = Depends(get_db)):
    """
    Get Leitner schedule hints for a set:
      - last completed Leitner study timestamp
      - next recommended review timestamp based on soonest card review date
    """
    flashcard_set = db.get(FlashcardSet, set_id)
    if not flashcard_set:
        raise HTTPException(status_code=404, detail="Set not found")

    last_session = (
        db.query(LearningSession)
        .filter(
            LearningSession.set_id == set_id,
            LearningSession.mode == "leitner",
            LearningSession.finished_at.isnot(None),
        )
        .order_by(LearningSession.finished_at.desc())
        .first()
    )
    last_studied_at = last_session.finished_at if last_session else None

    next_review_row = (
        db.query(Card.next_review)
        .filter(Card.set_id == set_id)
        .order_by(Card.next_review.asc())
        .first()
    )
    next_recommended_at = next_review_row[0] if next_review_row else None
    if next_recommended_at is not None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if next_recommended_at <= now:
            next_recommended_at = now

    return LeitnerScheduleResponse(
        set_id=set_id,
        last_studied_at=last_studied_at,
        next_recommended_at=next_recommended_at,
    )


@router.get(
    "/sets/{set_id}/progress",
    response_model=SetLearningProgressResponse | None,
)
def get_set_learning_progress(
    set_id: int,
    mode: str = Query(default=RANDOM_LOOP_MODE),
    db: Session = Depends(get_db),
):
    """Get persisted learning progress summary for setup/resume UI."""
    payload = get_set_progress(db=db, set_id=set_id, mode=mode)
    if payload is None:
        return None
    return SetLearningProgressResponse(**payload)


@router.post("/start", response_model=SessionStartResponse)
def start_learning_session(
    data: SessionStartRequest, db: Session = Depends(get_db)
):
    """
    Start a learning session.

    Leitner mode uses runtime queue behavior.
    Random Loop mode uses persistent progress behavior.
    """
    if data.mode == RANDOM_LOOP_MODE:
        try:
            payload = start_or_resume_random_loop_session(
                db=db,
                set_id=data.set_id,
                subset_size=data.subset_size,
                resume_if_exists=data.resume_if_exists,
                reset_progress=data.reset_progress,
                subset_card_ids=(data.subset_card_ids or data.card_ids),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        first_card = payload["first_card"]
        first_card_response = (
            LearningCardResponse.model_validate(first_card)
            if first_card is not None
            else None
        )
        return SessionStartResponse(
            session_id=payload["session"].id,
            mode=payload["session"].mode,
            total_cards=payload["session"].total_cards,
            first_card=first_card_response,
            progress_id=payload["progress_id"],
            resumed=payload["resumed"],
            awaiting_next_subset=payload["awaiting_next_subset"],
            cards_total=payload["cards_total"],
            cards_mastered_total=payload["cards_mastered_total"],
            cards_remaining_total=payload["cards_remaining_total"],
            current_subset_index=payload["current_subset_index"],
            subset_cards_total=payload["subset_cards_total"],
            subset_cards_mastered=payload["subset_cards_mastered"],
            subset_cards_remaining=payload["subset_cards_remaining"],
            subset_size=payload["subset_size"],
        )

    try:
        session, mode_instance = start_session(
            db=db,
            set_id=data.set_id,
            mode=data.mode,
            card_ids=data.card_ids,
            max_new_cards=data.max_new_cards,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    first_card_id = mode_instance.next_card()
    first_card_response = None
    if first_card_id is not None:
        first_card = db.get(Card, first_card_id)
        if not first_card:
            raise HTTPException(status_code=404, detail="Card not found")
        first_card_response = LearningCardResponse.model_validate(first_card)

    return SessionStartResponse(
        session_id=session.id,
        mode=session.mode,
        total_cards=session.total_cards,
        first_card=first_card_response,
    )


@router.get(
    "/{session_id}/next", response_model=LearningCardResponse | None
)
def get_next_card(session_id: int, db: Session = Depends(get_db)):
    """Get the current/next card for a session."""
    session = db.get(LearningSession, session_id)
    if session and session.mode == RANDOM_LOOP_MODE:
        try:
            state = get_random_loop_state(db=db, session_id=session_id)
        except ValueError as exc:
            detail = str(exc)
            code = 404 if "not found" in detail.lower() else 400
            raise HTTPException(status_code=code, detail=detail)
        card = state["current_card"]
        return (
            LearningCardResponse.model_validate(card) if card is not None else None
        )

    mode_instance = get_active_session(session_id)
    if not mode_instance:
        raise HTTPException(
            status_code=404, detail="Session not found or already finished"
        )

    card_id = mode_instance.next_card()
    if card_id is None:
        return None

    card = db.get(Card, card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")
    return LearningCardResponse.model_validate(card)


@router.get(
    "/{session_id}/state",
    response_model=SessionStateResponse,
)
def get_learning_state(session_id: int, db: Session = Depends(get_db)):
    """Hydrate full Random Loop session state (for refresh/resume)."""
    try:
        payload = get_random_loop_state(db=db, session_id=session_id)
    except ValueError as exc:
        detail = str(exc)
        code = 404 if "not found" in detail.lower() else 400
        raise HTTPException(status_code=code, detail=detail)

    current_card = payload["current_card"]
    current_card_response = (
        LearningCardResponse.model_validate(current_card)
        if current_card is not None
        else None
    )
    session = payload["session"]
    return SessionStateResponse(
        session_id=session.id,
        set_id=session.set_id,
        mode=session.mode,
        current_card=current_card_response,
        session_complete=payload["plan_complete"],
        total_correct=session.correct,
        total_incorrect=session.incorrect,
        score=float(session.score or 0.0),
        progress_id=payload["progress_id"],
        awaiting_next_subset=payload["awaiting_next_subset"],
        subset_complete=payload["subset_complete"],
        plan_complete=payload["plan_complete"],
        cards_total=payload["cards_total"],
        cards_mastered_total=payload["cards_mastered_total"],
        cards_remaining_total=payload["cards_remaining_total"],
        current_subset_index=payload["current_subset_index"],
        subset_cards_total=payload["subset_cards_total"],
        subset_cards_mastered=payload["subset_cards_mastered"],
        subset_cards_remaining=payload["subset_cards_remaining"],
        subset_size=payload["subset_size"],
    )


@router.get(
    "/{session_id}/pending-cards",
    response_model=PendingCardsResponse,
)
def get_pending_cards(
    session_id: int,
    query: str = Query(default=""),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """List pending cards for manual subset selection."""
    try:
        payload = list_pending_cards(
            db=db,
            session_id=session_id,
            query=query,
            offset=offset,
            limit=limit,
        )
    except ValueError as exc:
        detail = str(exc)
        code = 404 if "not found" in detail.lower() else 400
        raise HTTPException(status_code=code, detail=detail)
    return PendingCardsResponse(**payload)


@router.post(
    "/{session_id}/next-subset",
    response_model=SessionStateResponse,
)
def activate_next_subset(
    session_id: int,
    data: NextSubsetRequest,
    db: Session = Depends(get_db),
):
    """Activate next subset automatically or with manual card IDs."""
    try:
        payload = activate_next_subset_for_session(
            db=db,
            session_id=session_id,
            card_ids=data.card_ids,
            subset_size=data.subset_size,
        )
    except ValueError as exc:
        detail = str(exc)
        code = 404 if "not found" in detail.lower() else 400
        raise HTTPException(status_code=code, detail=detail)

    current_card = payload["current_card"]
    current_card_response = (
        LearningCardResponse.model_validate(current_card)
        if current_card is not None
        else None
    )
    session = payload["session"]
    return SessionStateResponse(
        session_id=session.id,
        set_id=session.set_id,
        mode=session.mode,
        current_card=current_card_response,
        session_complete=payload["plan_complete"],
        total_correct=session.correct,
        total_incorrect=session.incorrect,
        score=float(session.score or 0.0),
        progress_id=payload["progress_id"],
        awaiting_next_subset=payload["awaiting_next_subset"],
        subset_complete=payload["subset_complete"],
        plan_complete=payload["plan_complete"],
        cards_total=payload["cards_total"],
        cards_mastered_total=payload["cards_mastered_total"],
        cards_remaining_total=payload["cards_remaining_total"],
        current_subset_index=payload["current_subset_index"],
        subset_cards_total=payload["subset_cards_total"],
        subset_cards_mastered=payload["subset_cards_mastered"],
        subset_cards_remaining=payload["subset_cards_remaining"],
        subset_size=payload["subset_size"],
    )


@router.post("/{session_id}/answer", response_model=AnswerResponse)
def submit_answer(
    session_id: int,
    data: AnswerRequest,
    db: Session = Depends(get_db),
):
    """
    Submit an answer for the current card.

    Leitner: runtime queue update.
    Random Loop: persistent plan update.
    """
    session = db.get(LearningSession, session_id)
    if session and session.mode == RANDOM_LOOP_MODE:
        rating = data.rating if data.rating else ("good" if data.correct else "again")
        is_correct = rating != "again"
        try:
            payload = submit_random_loop_answer(
                db=db,
                session_id=session_id,
                card_id=data.card_id,
                is_correct=is_correct,
            )
        except ValueError as exc:
            detail = str(exc)
            code = 404 if "not found" in detail.lower() else 400
            raise HTTPException(status_code=code, detail=detail)

        next_card = payload["next_card"]
        next_card_response = (
            LearningCardResponse.model_validate(next_card)
            if next_card is not None
            else None
        )
        persisted_session = payload["session"]
        return AnswerResponse(
            rating=rating,
            correct=is_correct,
            cards_remaining=payload["subset_cards_remaining"],
            total_correct=persisted_session.correct,
            total_incorrect=persisted_session.incorrect,
            next_card=next_card_response,
            session_complete=payload["plan_complete"],
            subset_complete=payload["subset_complete"],
            awaiting_next_subset=payload["awaiting_next_subset"],
            plan_complete=payload["plan_complete"],
            progress_id=payload["progress_id"],
            cards_total=payload["cards_total"],
            cards_mastered_total=payload["cards_mastered_total"],
            cards_remaining_total=payload["cards_remaining_total"],
            current_subset_index=payload["current_subset_index"],
            subset_cards_total=payload["subset_cards_total"],
            subset_cards_mastered=payload["subset_cards_mastered"],
            subset_cards_remaining=payload["subset_cards_remaining"],
            subset_size=payload["subset_size"],
        )

    mode_instance = get_active_session(session_id)
    if not mode_instance:
        raise HTTPException(
            status_code=404, detail="Session not found or already finished"
        )

    mode_instance.db = db

    if data.rating:
        rating = data.rating
    else:
        rating = "good" if data.correct else "again"
    is_correct = rating != "again"

    mode_instance.process_answer(card_id=data.card_id, rating=rating)

    session = db.get(LearningSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if is_correct:
        session.correct += 1
    else:
        session.incorrect += 1

    next_card_id = mode_instance.next_card()
    next_card_response = None
    session_complete = False

    if next_card_id is not None:
        db.commit()
        next_card = db.get(Card, next_card_id)
        if not next_card:
            raise HTTPException(status_code=404, detail="Card not found")
        next_card_response = LearningCardResponse.model_validate(next_card)
    else:
        session_complete = True
        finish_session(db=db, session_id=session_id)

    return AnswerResponse(
        rating=rating,
        correct=is_correct,
        cards_remaining=len(mode_instance.remaining_cards),
        total_correct=session.correct,
        total_incorrect=session.incorrect,
        next_card=next_card_response,
        session_complete=session_complete,
    )


@router.get(
    "/{session_id}/results", response_model=SessionResultsResponse
)
def get_session_results(
    session_id: int, db: Session = Depends(get_db)
):
    """Get final (or latest persisted) session results."""
    session = db.get(LearningSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return SessionResultsResponse(
        session_id=session.id,
        mode=session.mode,
        total_cards=session.total_cards,
        correct=session.correct,
        incorrect=session.incorrect,
        score=float(session.score or 0.0),
        started_at=session.started_at,
        finished_at=session.finished_at,
    )
