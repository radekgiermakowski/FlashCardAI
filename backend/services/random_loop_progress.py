"""
Persistent Random Loop progress engine.

This module implements Random Loop 2.0:
  - subset/chunk-based study for large sets
  - persistent progress in DB (resume after restart)
  - merge-on-change behavior when set cards are added/removed
"""

from __future__ import annotations

import random
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import (
    Card,
    FlashcardSet,
    LearningProgress,
    LearningProgressCard,
    LearningSession,
)

RANDOM_LOOP_MODE = "random_loop"
STATUS_IN_PROGRESS = "in_progress"
STATUS_COMPLETED = "completed"

STAGE_PENDING = "pending"
STAGE_ACTIVE = "active"
STAGE_MASTERED = "mastered"

DEFAULT_SUBSET_SIZE = 30
MIN_SUBSET_SIZE = 1
MAX_SUBSET_SIZE = 200


def _now_naive_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _normalize_subset_size(value: int | None) -> int:
    if value is None:
        return DEFAULT_SUBSET_SIZE
    return max(MIN_SUBSET_SIZE, min(MAX_SUBSET_SIZE, int(value)))


def _compute_score(correct: int, incorrect: int) -> float:
    total = int(correct or 0) + int(incorrect or 0)
    return round((int(correct or 0) / total) * 100.0, 1) if total > 0 else 0.0


def _count_stage(db: Session, progress_id: int, stage: str) -> int:
    db.flush()
    return (
        db.query(func.count(LearningProgressCard.id))
        .filter(
            LearningProgressCard.progress_id == progress_id,
            LearningProgressCard.stage == stage,
        )
        .scalar()
        or 0
    )


def _recompute_totals(db: Session, progress: LearningProgress) -> None:
    db.flush()
    total = (
        db.query(func.count(LearningProgressCard.id))
        .filter(LearningProgressCard.progress_id == progress.id)
        .scalar()
        or 0
    )
    mastered = _count_stage(db, progress.id, STAGE_MASTERED)
    remaining = max(0, total - mastered)
    progress.cards_total = int(total)
    progress.cards_mastered_total = int(mastered)
    progress.cards_remaining_total = int(remaining)


def _mark_progress_completed(progress: LearningProgress) -> None:
    progress.status = STATUS_COMPLETED
    progress.current_card_id = None
    progress.active_round = 0
    progress.cards_remaining_total = 0
    progress.finished_at = _now_naive_utc()


def _finish_learning_session(session: LearningSession) -> None:
    if session.finished_at is not None:
        return
    session.finished_at = _now_naive_utc()
    session.score = _compute_score(session.correct, session.incorrect)


def close_legacy_random_loop_sessions(db: Session, set_id: int) -> int:
    """
    Close old random_loop sessions that do not have progress_id.
    """
    legacy = (
        db.query(LearningSession)
        .filter(
            LearningSession.set_id == set_id,
            LearningSession.mode == RANDOM_LOOP_MODE,
            LearningSession.progress_id.is_(None),
            LearningSession.finished_at.is_(None),
        )
        .all()
    )
    for session in legacy:
        _finish_learning_session(session)
    return len(legacy)


def _reset_progress(
    db: Session,
    progress: LearningProgress,
    subset_size: int | None,
) -> None:
    db.query(LearningProgressCard).filter(
        LearningProgressCard.progress_id == progress.id
    ).delete(synchronize_session=False)

    card_ids = [
        row[0]
        for row in db.query(Card.id)
        .filter(Card.set_id == progress.set_id)
        .order_by(Card.id.asc())
        .all()
    ]
    for card_id in card_ids:
        db.add(
            LearningProgressCard(
                progress_id=progress.id,
                card_id=card_id,
                stage=STAGE_PENDING,
            )
        )

    progress.status = STATUS_IN_PROGRESS
    progress.subset_size = _normalize_subset_size(subset_size)
    progress.strategy = "hybrid"
    progress.mastery_rule = "one_correct"
    progress.active_subset_index = 0
    progress.active_round = 0
    progress.current_card_id = None
    progress.cards_total = len(card_ids)
    progress.cards_mastered_total = 0
    progress.cards_remaining_total = len(card_ids)
    progress.started_at = _now_naive_utc()
    progress.updated_at = _now_naive_utc()
    progress.finished_at = None
    db.flush()


def sync_progress_with_set_changes(
    db: Session, progress: LearningProgress
) -> LearningProgress:
    """
    Merge current set cards into progress:
      - add newly created cards as pending
      - remove deleted cards from progress
    """
    set_card_ids = {
        row[0]
        for row in db.query(Card.id)
        .filter(Card.set_id == progress.set_id)
        .all()
    }

    progress_rows = (
        db.query(LearningProgressCard)
        .filter(LearningProgressCard.progress_id == progress.id)
        .all()
    )
    by_card_id = {row.card_id: row for row in progress_rows}

    for card_id in set_card_ids:
        if card_id not in by_card_id:
            db.add(
                LearningProgressCard(
                    progress_id=progress.id,
                    card_id=card_id,
                    stage=STAGE_PENDING,
                )
            )

    removed_card_ids = set(by_card_id.keys()) - set_card_ids
    if removed_card_ids:
        db.query(LearningProgressCard).filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.card_id.in_(removed_card_ids),
        ).delete(synchronize_session=False)
        if progress.current_card_id in removed_card_ids:
            progress.current_card_id = None

    _recompute_totals(db, progress)

    # If new cards arrived after completion, reopen the plan.
    if progress.cards_remaining_total > 0 and progress.status == STATUS_COMPLETED:
        progress.status = STATUS_IN_PROGRESS
        progress.finished_at = None

    # Empty set means no work left.
    if progress.cards_total == 0:
        _mark_progress_completed(progress)

    # Safety: avoid dangling pointer.
    if progress.current_card_id is not None:
        exists = (
            db.query(LearningProgressCard.id)
            .filter(
                LearningProgressCard.progress_id == progress.id,
                LearningProgressCard.card_id == progress.current_card_id,
                LearningProgressCard.stage == STAGE_ACTIVE,
            )
            .first()
        )
        if not exists:
            progress.current_card_id = None

    progress.updated_at = _now_naive_utc()
    return progress


def _activate_subset(
    db: Session,
    progress: LearningProgress,
    selected_card_ids: list[int] | None = None,
) -> int | None:
    active_count = _count_stage(db, progress.id, STAGE_ACTIVE)
    if active_count > 0:
        raise ValueError("Cannot activate subset: current subset is not finished.")

    pending_rows = (
        db.query(LearningProgressCard)
        .filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.stage == STAGE_PENDING,
        )
        .order_by(LearningProgressCard.card_id.asc())
        .all()
    )
    if not pending_rows:
        progress.current_card_id = None
        if progress.cards_remaining_total == 0:
            _mark_progress_completed(progress)
        return None

    pending_by_card = {row.card_id: row for row in pending_rows}
    subset_size = _normalize_subset_size(progress.subset_size)

    if selected_card_ids is None:
        chosen_ids = [row.card_id for row in pending_rows[:subset_size]]
    else:
        deduped = list(dict.fromkeys(selected_card_ids))
        if not deduped:
            raise ValueError("Manual subset cannot be empty.")
        if len(deduped) > subset_size:
            raise ValueError(
                f"Manual subset exceeds subset_size={subset_size}."
            )
        invalid = [card_id for card_id in deduped if card_id not in pending_by_card]
        if invalid:
            raise ValueError(
                "Manual subset contains cards that are not pending in this progress."
            )
        chosen_ids = deduped

    progress.active_subset_index = int(progress.active_subset_index or 0) + 1
    progress.active_round = 1
    subset_index = progress.active_subset_index

    random_order = list(chosen_ids)
    random.shuffle(random_order)

    for order, card_id in enumerate(random_order, start=1):
        row = pending_by_card[card_id]
        row.stage = STAGE_ACTIVE
        row.subset_index = subset_index
        row.round_seen = False
        row.round_failed = False
        row.round_order = order

    progress.current_card_id = random_order[0] if random_order else None
    progress.updated_at = _now_naive_utc()
    _recompute_totals(db, progress)
    return progress.current_card_id


def _select_next_active_card(
    db: Session,
    progress: LearningProgress,
) -> tuple[int | None, bool, bool, bool]:
    """
    Returns:
      (next_card_id, subset_complete, awaiting_next_subset, plan_complete)
    """
    active_rows = (
        db.query(LearningProgressCard)
        .filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.stage == STAGE_ACTIVE,
        )
        .all()
    )

    if not active_rows:
        progress.current_card_id = None
        progress.active_round = 0
        pending_count = _count_stage(db, progress.id, STAGE_PENDING)
        if pending_count == 0:
            _mark_progress_completed(progress)
            return None, True, False, True
        progress.updated_at = _now_naive_utc()
        return None, True, True, False

    candidate = (
        db.query(LearningProgressCard)
        .filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.stage == STAGE_ACTIVE,
            LearningProgressCard.round_seen.is_(False),
        )
        .order_by(
            LearningProgressCard.round_order.asc(),
            LearningProgressCard.card_id.asc(),
        )
        .first()
    )
    if candidate:
        progress.current_card_id = candidate.card_id
        progress.updated_at = _now_naive_utc()
        return candidate.card_id, False, False, False

    failed_rows = (
        db.query(LearningProgressCard)
        .filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.stage == STAGE_ACTIVE,
            LearningProgressCard.round_failed.is_(True),
        )
        .order_by(LearningProgressCard.card_id.asc())
        .all()
    )
    if failed_rows:
        progress.active_round = int(progress.active_round or 1) + 1
        failed = list(failed_rows)
        random.shuffle(failed)
        for order, row in enumerate(failed, start=1):
            row.round_seen = False
            row.round_failed = False
            row.round_order = order
        progress.current_card_id = failed[0].card_id
        progress.updated_at = _now_naive_utc()
        return progress.current_card_id, False, False, False

    progress.current_card_id = None
    progress.active_round = 0
    pending_count = _count_stage(db, progress.id, STAGE_PENDING)
    if pending_count == 0:
        _mark_progress_completed(progress)
        return None, True, False, True
    progress.updated_at = _now_naive_utc()
    return None, True, True, False


def _subset_snapshot(db: Session, progress: LearningProgress) -> tuple[int, int, int]:
    db.flush()
    subset_index = int(progress.active_subset_index or 0)
    if subset_index <= 0:
        return 0, 0, 0

    subset_total = (
        db.query(func.count(LearningProgressCard.id))
        .filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.subset_index == subset_index,
        )
        .scalar()
        or 0
    )
    subset_mastered = (
        db.query(func.count(LearningProgressCard.id))
        .filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.subset_index == subset_index,
            LearningProgressCard.stage == STAGE_MASTERED,
        )
        .scalar()
        or 0
    )
    subset_remaining = (
        db.query(func.count(LearningProgressCard.id))
        .filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.subset_index == subset_index,
            LearningProgressCard.stage == STAGE_ACTIVE,
        )
        .scalar()
        or 0
    )
    return int(subset_total), int(subset_mastered), int(subset_remaining)


def build_progress_payload(db: Session, progress: LearningProgress) -> dict:
    _recompute_totals(db, progress)
    subset_total, subset_mastered, subset_remaining = _subset_snapshot(db, progress)
    awaiting_next_subset = (
        progress.status == STATUS_IN_PROGRESS
        and progress.current_card_id is None
        and subset_remaining == 0
        and progress.cards_remaining_total > 0
    )
    plan_complete = (
        progress.status == STATUS_COMPLETED or progress.cards_remaining_total == 0
    )
    subset_complete = subset_total > 0 and subset_remaining == 0
    return {
        "progress_id": progress.id,
        "awaiting_next_subset": awaiting_next_subset,
        "plan_complete": plan_complete,
        "subset_complete": subset_complete,
        "cards_total": int(progress.cards_total or 0),
        "cards_mastered_total": int(progress.cards_mastered_total or 0),
        "cards_remaining_total": int(progress.cards_remaining_total or 0),
        "current_subset_index": int(progress.active_subset_index or 0),
        "subset_cards_total": subset_total,
        "subset_cards_mastered": subset_mastered,
        "subset_cards_remaining": subset_remaining,
        "subset_size": int(progress.subset_size or DEFAULT_SUBSET_SIZE),
    }


def _get_progress_for_session(
    db: Session, session_id: int
) -> tuple[LearningSession, LearningProgress]:
    session = db.get(LearningSession, session_id)
    if not session:
        raise ValueError("Session not found")
    if session.mode != RANDOM_LOOP_MODE:
        raise ValueError("Session is not Random Loop mode")
    if session.progress_id is None:
        _finish_learning_session(session)
        db.commit()
        raise ValueError(
            "Legacy Random Loop session cannot be resumed. Start a new session."
        )
    progress = db.get(LearningProgress, session.progress_id)
    if not progress:
        raise ValueError("Learning progress not found for this session")
    return session, progress


def start_or_resume_random_loop_session(
    db: Session,
    set_id: int,
    subset_size: int | None = None,
    resume_if_exists: bool = True,
    reset_progress: bool = False,
    subset_card_ids: list[int] | None = None,
) -> dict:
    flashcard_set = db.get(FlashcardSet, set_id)
    if not flashcard_set:
        raise ValueError("Set not found")

    card_exists = db.query(Card.id).filter(Card.set_id == set_id).first()
    if not card_exists:
        raise ValueError("Cannot start session: set has no cards.")

    close_legacy_random_loop_sessions(db, set_id)

    progress = (
        db.query(LearningProgress)
        .filter(
            LearningProgress.set_id == set_id,
            LearningProgress.mode == RANDOM_LOOP_MODE,
        )
        .first()
    )
    resumed = False
    normalized_subset_size = _normalize_subset_size(
        subset_size if subset_size is not None else (progress.subset_size if progress else None)
    )

    if progress is None:
        progress = LearningProgress(
            set_id=set_id,
            mode=RANDOM_LOOP_MODE,
            status=STATUS_IN_PROGRESS,
            subset_size=normalized_subset_size,
            strategy="hybrid",
            mastery_rule="one_correct",
            active_subset_index=0,
            active_round=0,
            current_card_id=None,
            started_at=_now_naive_utc(),
        )
        db.add(progress)
        db.flush()
        _reset_progress(db, progress, normalized_subset_size)
    else:
        sync_progress_with_set_changes(db, progress)
        if reset_progress or not resume_if_exists or progress.status == STATUS_COMPLETED:
            _reset_progress(db, progress, normalized_subset_size)
        else:
            progress.subset_size = normalized_subset_size
            resumed = True

    sync_progress_with_set_changes(db, progress)

    if progress.current_card_id is None and progress.status == STATUS_IN_PROGRESS:
        active_count = _count_stage(db, progress.id, STAGE_ACTIVE)
        pending_count = _count_stage(db, progress.id, STAGE_PENDING)

        if active_count > 0:
            _select_next_active_card(db, progress)
        elif pending_count > 0:
            _activate_subset(db, progress, subset_card_ids)
        else:
            _mark_progress_completed(progress)

    session = (
        db.query(LearningSession)
        .filter(
            LearningSession.progress_id == progress.id,
            LearningSession.mode == RANDOM_LOOP_MODE,
            LearningSession.finished_at.is_(None),
        )
        .order_by(LearningSession.started_at.desc())
        .first()
    )
    if session is None:
        session = LearningSession(
            set_id=set_id,
            mode=RANDOM_LOOP_MODE,
            progress_id=progress.id,
            total_cards=progress.cards_total,
            correct=0,
            incorrect=0,
            score=0.0,
            started_at=_now_naive_utc(),
        )
        db.add(session)
        db.flush()
    else:
        resumed = True
        session.total_cards = progress.cards_total

    payload = build_progress_payload(db, progress)
    first_card = db.get(Card, progress.current_card_id) if progress.current_card_id else None

    db.commit()
    db.refresh(session)
    db.refresh(progress)

    return {
        "session": session,
        "progress": progress,
        "first_card": first_card,
        "resumed": resumed,
        **payload,
    }


def get_set_progress(
    db: Session, set_id: int, mode: str = RANDOM_LOOP_MODE
) -> dict | None:
    if mode != RANDOM_LOOP_MODE:
        return None

    progress = (
        db.query(LearningProgress)
        .filter(
            LearningProgress.set_id == set_id,
            LearningProgress.mode == RANDOM_LOOP_MODE,
        )
        .first()
    )
    if progress is None:
        return None

    sync_progress_with_set_changes(db, progress)
    payload = build_progress_payload(db, progress)
    open_session = (
        db.query(LearningSession)
        .filter(
            LearningSession.progress_id == progress.id,
            LearningSession.mode == RANDOM_LOOP_MODE,
            LearningSession.finished_at.is_(None),
        )
        .order_by(LearningSession.started_at.desc())
        .first()
    )
    db.commit()
    return {
        "set_id": set_id,
        "mode": mode,
        "status": progress.status,
        "session_id": open_session.id if open_session else None,
        **payload,
    }


def get_random_loop_state(db: Session, session_id: int) -> dict:
    session, progress = _get_progress_for_session(db, session_id)
    sync_progress_with_set_changes(db, progress)

    if progress.current_card_id is None and progress.status == STATUS_IN_PROGRESS:
        active_count = _count_stage(db, progress.id, STAGE_ACTIVE)
        if active_count > 0:
            _select_next_active_card(db, progress)

    payload = build_progress_payload(db, progress)
    current_card = db.get(Card, progress.current_card_id) if progress.current_card_id else None

    # Keep session total in sync with plan.
    session.total_cards = progress.cards_total
    if payload["plan_complete"]:
        _finish_learning_session(session)

    db.commit()
    db.refresh(session)
    db.refresh(progress)

    return {
        "session": session,
        "progress": progress,
        "current_card": current_card,
        **payload,
    }


def list_pending_cards(
    db: Session,
    session_id: int,
    query: str = "",
    offset: int = 0,
    limit: int = 20,
) -> dict:
    _, progress = _get_progress_for_session(db, session_id)
    sync_progress_with_set_changes(db, progress)

    safe_offset = max(0, int(offset or 0))
    safe_limit = max(1, min(100, int(limit or 20)))

    rows_query = (
        db.query(Card.id, Card.phrase, Card.polish_meaning)
        .join(
            LearningProgressCard,
            LearningProgressCard.card_id == Card.id,
        )
        .filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.stage == STAGE_PENDING,
        )
    )
    q = (query or "").strip()
    if q:
        rows_query = rows_query.filter(Card.phrase.ilike(f"%{q}%"))

    total = rows_query.count()
    rows = (
        rows_query.order_by(Card.id.asc())
        .offset(safe_offset)
        .limit(safe_limit)
        .all()
    )
    return {
        "items": [
            {
                "card_id": row.id,
                "phrase": row.phrase,
                "polish_meaning": row.polish_meaning or "",
            }
            for row in rows
        ],
        "total": int(total),
        "offset": safe_offset,
        "limit": safe_limit,
        "query": q,
        "subset_size": int(progress.subset_size or DEFAULT_SUBSET_SIZE),
    }


def activate_next_subset_for_session(
    db: Session,
    session_id: int,
    card_ids: list[int] | None = None,
    subset_size: int | None = None,
) -> dict:
    session, progress = _get_progress_for_session(db, session_id)
    sync_progress_with_set_changes(db, progress)
    if subset_size is not None:
        progress.subset_size = _normalize_subset_size(subset_size)

    active_count = _count_stage(db, progress.id, STAGE_ACTIVE)
    if active_count > 0:
        raise ValueError("Current subset is not completed yet.")

    pending_count = _count_stage(db, progress.id, STAGE_PENDING)
    if pending_count == 0:
        _mark_progress_completed(progress)
        _finish_learning_session(session)
        db.commit()
        return get_random_loop_state(db, session_id)

    _activate_subset(db, progress, card_ids)
    session.total_cards = progress.cards_total
    db.commit()
    return get_random_loop_state(db, session_id)


def submit_random_loop_answer(
    db: Session,
    session_id: int,
    card_id: int,
    is_correct: bool,
) -> dict:
    session, progress = _get_progress_for_session(db, session_id)
    sync_progress_with_set_changes(db, progress)

    if progress.status == STATUS_COMPLETED:
        _finish_learning_session(session)
        db.commit()
        return get_random_loop_state(db, session_id)

    if progress.current_card_id is None:
        active_count = _count_stage(db, progress.id, STAGE_ACTIVE)
        if active_count > 0:
            _select_next_active_card(db, progress)
        else:
            pending_count = _count_stage(db, progress.id, STAGE_PENDING)
            if pending_count > 0:
                raise ValueError(
                    "Subset completed. Activate next subset to continue."
                )
            _mark_progress_completed(progress)
            _finish_learning_session(session)
            db.commit()
            return get_random_loop_state(db, session_id)

    if progress.current_card_id != card_id:
        raise ValueError("Submitted card does not match the current card.")

    row = (
        db.query(LearningProgressCard)
        .filter(
            LearningProgressCard.progress_id == progress.id,
            LearningProgressCard.card_id == card_id,
        )
        .first()
    )
    if row is None or row.stage != STAGE_ACTIVE:
        raise ValueError("Card is not active in the current subset.")

    now = _now_naive_utc()
    row.round_seen = True
    row.last_answer_at = now

    if is_correct:
        row.success_count = int(row.success_count or 0) + 1
        row.stage = STAGE_MASTERED
        row.round_failed = False
        row.round_order = None
        session.correct = int(session.correct or 0) + 1
    else:
        row.fail_count = int(row.fail_count or 0) + 1
        row.round_failed = True
        session.incorrect = int(session.incorrect or 0) + 1

    _recompute_totals(db, progress)
    next_card_id, subset_complete, awaiting_next_subset, plan_complete = (
        _select_next_active_card(db, progress)
    )

    session.total_cards = progress.cards_total
    if plan_complete:
        _finish_learning_session(session)
    else:
        session.score = _compute_score(session.correct, session.incorrect)

    payload = build_progress_payload(db, progress)
    next_card = db.get(Card, next_card_id) if next_card_id else None

    db.commit()
    db.refresh(session)
    db.refresh(progress)

    return {
        "session": session,
        "progress": progress,
        "next_card": next_card,
        "subset_complete": subset_complete,
        "awaiting_next_subset": awaiting_next_subset,
        "plan_complete": plan_complete,
        **payload,
    }
