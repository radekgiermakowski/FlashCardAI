"""
Learning engine implementing Leitner System and Random Loop modes.

Each mode manages its own card ordering and progression logic.
Session state is stored in-memory (per session ID) and persisted
to the database when the session completes.

To add a new learning mode:
    1. Create a new class inheriting from BaseLearningMode.
    2. Register it in LEARNING_MODES dict.
    3. The router will pick it up automatically.
"""

import random
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from models import Card, LearningSession


# =============================================================================
# Base Learning Mode (extensible interface)
# =============================================================================

class BaseLearningMode(ABC):
    """
    Abstract base class for learning modes.

    Subclasses must implement get_cards() to define card ordering
    and process_answer() to handle answer feedback.
    """

    def __init__(self, db: Session | None, session_id: int, cards: list):
        self.db = db
        self.session_id = session_id
        self.all_cards = cards
        # Keep only card IDs in memory so state survives request-bound DB sessions.
        self.remaining_cards: list[int] = []
        self.current_card_id: int | None = None

    @abstractmethod
    def get_cards(self) -> list[int]:
        """Return the ordered list of cards for this session."""
        pass

    @abstractmethod
    def process_answer(self, card_id: int, rating: str) -> None:
        """Process a user's answer for the given card."""
        pass

    def next_card(self) -> int | None:
        """Get the next card to show. Returns None if session is done."""
        if not self.remaining_cards:
            self.current_card_id = None
            return None
        self.current_card_id = self.remaining_cards.pop(0)
        return self.current_card_id

    def is_complete(self) -> bool:
        """Check if the session is finished."""
        return len(self.remaining_cards) == 0 and self.current_card_id is None


# =============================================================================
# Leitner System Mode
# =============================================================================

# Review intervals per Leitner box (in days)
LEITNER_INTERVALS = {
    1: 1,    # Box 1: review daily
    2: 3,    # Box 2: every 3 days
    3: 7,    # Box 3: weekly
    4: 14,   # Box 4: bi-weekly
    5: 30,   # Box 5: monthly
}

# Leitner+ tuning constants
LEITNER_DEFAULT_MAX_NEW_CARDS = 10
LEITNER_FALLBACK_CARDS = 10
LEITNER_RETRY_GAP = 2
LEITNER_NEW_STEPS = 2
LEITNER_NEW_STEP_MINUTES = 10


class LeitnerMode(BaseLearningMode):
    """
    Leitner spaced repetition system.

    Cards are placed in boxes 1–5. Correct answers move a card
    up one box; incorrect answers send it back to box 1.
    Cards due for review are prioritized by box number (lower first).
    """

    def __init__(self, db: Session | None, session_id: int, cards: list):
        super().__init__(db, session_id, cards)
        self.max_new_cards = LEITNER_DEFAULT_MAX_NEW_CARDS
        self.new_card_ids: set[int] = set()
        self.new_step_progress: dict[int, int] = {}

    def _is_due(self, card: Card, now: datetime) -> bool:
        return card.next_review is None or card.next_review <= now

    def _is_new_card(self, card: Card) -> bool:
        return card.times_correct == 0 and card.times_incorrect == 0

    def _interleave_by_box(self, cards: list[Card]) -> list[Card]:
        """
        Interleave cards by Leitner box to reduce long streaks
        of same-difficulty cards.
        """
        buckets: dict[int, list[Card]] = {box: [] for box in range(1, 6)}
        for card in cards:
            buckets.setdefault(card.leitner_box, []).append(card)

        ordered: list[Card] = []
        while any(buckets[box] for box in buckets):
            for box in range(1, 6):
                if buckets[box]:
                    ordered.append(buckets[box].pop(0))
        return ordered

    def _enqueue_retry(self, card_id: int, gap: int = LEITNER_RETRY_GAP) -> None:
        """Reinsert a card soon in the queue for immediate reinforcement."""
        if card_id in self.remaining_cards:
            return
        position = min(max(gap, 0), len(self.remaining_cards))
        self.remaining_cards.insert(position, card_id)

    def _interval_for_rating(self, box: int, rating: str) -> int:
        base_days = LEITNER_INTERVALS.get(box, 1)
        if rating == "hard":
            return max(1, int(round(base_days * 0.5)))
        if rating == "easy":
            return max(1, int(round(base_days * 1.5)))
        return base_days

    def get_cards(self) -> list[int]:
        """
        Select due cards and cap the number of new cards per session.

        Leitner+ behavior:
          - prioritize due cards
          - interleave boxes
          - limit new-card load for faster, higher-quality sessions
        """
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        due_cards = [card for card in self.all_cards if self._is_due(card, now)]
        due_known = [card for card in due_cards if not self._is_new_card(card)]
        due_new = [card for card in due_cards if self._is_new_card(card)]

        due_known.sort(
            key=lambda c: (
                c.leitner_box,
                c.next_review or now,
                c.id,
            )
        )
        ordered_known = self._interleave_by_box(due_known)

        due_new.sort(key=lambda c: (c.created_at, c.id))
        selected_new = due_new[: self.max_new_cards]

        selected_cards = ordered_known + selected_new

        # If there is nothing due, show a small focused batch of upcoming cards.
        if not selected_cards:
            upcoming_cards = sorted(
                self.all_cards,
                key=lambda c: (
                    c.next_review or now,
                    c.leitner_box,
                    c.id,
                ),
            )
            selected_cards = upcoming_cards[:LEITNER_FALLBACK_CARDS]

        self.new_card_ids = {
            card.id for card in selected_cards if self._is_new_card(card)
        }
        self.new_step_progress = {card_id: 0 for card_id in self.new_card_ids}
        self.remaining_cards = [card.id for card in selected_cards]
        return self.remaining_cards

    def process_answer(self, card_id: int, rating: str) -> None:
        """
        Update card state with 4-level Leitner+ rating:
          - again: reset + immediate retry in session
          - hard: keep box, shorter interval
          - good: +1 box
          - easy: +2 boxes

        New cards require two successful recalls in-session before graduation.
        """
        if self.db is None:
            return

        card = self.db.get(Card, card_id)
        if not card:
            return

        now = datetime.now(timezone.utc)
        normalized_rating = (rating or "good").lower()
        if normalized_rating not in {"again", "hard", "good", "easy"}:
            normalized_rating = "good"

        if normalized_rating == "again":
            card.leitner_box = 1
            card.times_incorrect += 1
            card.next_review = (now + timedelta(days=1)).replace(tzinfo=None)
            if card_id in self.new_card_ids:
                self.new_step_progress[card_id] = 0
            self._enqueue_retry(card_id, gap=1)
            return

        # Positive ratings count as successful recalls.
        card.times_correct += 1

        # New-card phase: force short reinforcement loops.
        if card_id in self.new_card_ids:
            progress = self.new_step_progress.get(card_id, 0) + 1
            self.new_step_progress[card_id] = progress

            if progress < LEITNER_NEW_STEPS:
                card.leitner_box = 1
                card.next_review = (
                    now + timedelta(minutes=LEITNER_NEW_STEP_MINUTES)
                ).replace(tzinfo=None)
                self._enqueue_retry(card_id, gap=LEITNER_RETRY_GAP)
                return

            self.new_card_ids.discard(card_id)
            self.new_step_progress.pop(card_id, None)

        current_box = card.leitner_box
        if normalized_rating == "hard":
            next_box = max(1, current_box)
        elif normalized_rating == "easy":
            next_box = min(current_box + 2, 5)
        else:  # good
            next_box = min(current_box + 1, 5)

        card.leitner_box = next_box
        interval_days = self._interval_for_rating(next_box, normalized_rating)
        card.next_review = (now + timedelta(days=interval_days)).replace(
            tzinfo=None
        )

        # Hard answers in low boxes benefit from one extra short revisit.
        if normalized_rating == "hard" and next_box <= 2:
            self._enqueue_retry(card_id, gap=LEITNER_RETRY_GAP + 1)

        # Commit is handled by the router to keep card/session updates atomic.


# =============================================================================
# Random Loop Mode
# =============================================================================

class RandomLoopMode(BaseLearningMode):
    """
    Random loop learning mode.

    Cards are presented in random order. Incorrect cards are collected
    and repeated in a new round at the end, continuing until the user
    gets all cards correct in a single pass.
    """

    def __init__(self, db: Session | None, session_id: int, cards: list):
        super().__init__(db, session_id, cards)
        self.failed_cards: list[int] = []

    def get_cards(self) -> list[int]:
        """Shuffle all cards randomly for the first round."""
        card_ids = [card.id for card in self.all_cards]
        random.shuffle(card_ids)
        self.remaining_cards = card_ids
        return card_ids

    def process_answer(self, card_id: int, rating: str) -> None:
        """
        Track the answer; failed cards are gathered for retry.

        Also updates the card's cumulative statistics.
        """
        if self.db is None:
            return

        card = self.db.get(Card, card_id)
        if not card:
            return

        normalized_rating = (rating or "good").lower()
        if normalized_rating == "again":
            card.times_incorrect += 1
            # Add to failed pile for replay
            self.failed_cards.append(card_id)
        else:
            card.times_correct += 1

        # Commit is handled by the router to keep card/session updates atomic.

    def next_card(self) -> int | None:
        """
        Get the next card. When the round ends, start a new round
        with only the failed cards (shuffled again).
        """
        if not self.remaining_cards:
            # Round finished — check if there are failed cards to retry
            if self.failed_cards:
                self.remaining_cards = list(self.failed_cards)
                random.shuffle(self.remaining_cards)
                self.failed_cards = []
            else:
                self.current_card_id = None
                return None

        self.current_card_id = self.remaining_cards.pop(0)
        return self.current_card_id


# =============================================================================
# Mode Registry — add new modes here
# =============================================================================

LEARNING_MODES: dict[str, type[BaseLearningMode]] = {
    "leitner": LeitnerMode,
    "random_loop": RandomLoopMode,
}


# =============================================================================
# Active Session Manager
# =============================================================================

# In-memory store for active sessions (session_id → mode instance)
_active_sessions: dict[int, BaseLearningMode] = {}


def start_session(
    db: Session,
    set_id: int,
    mode: str,
    card_ids: list[int] | None = None,
    max_new_cards: int | None = None,
) -> tuple[LearningSession, BaseLearningMode]:
    """
    Create a new learning session and initialize the learning mode.

    Args:
        db: Database session.
        set_id: ID of the flashcard set to study.
        mode: Learning mode key ('leitner' or 'random_loop').
        card_ids: Optional card IDs to restrict the session to.
        max_new_cards: Optional per-session limit for new Leitner cards.

    Returns:
        Tuple of (LearningSession, BaseLearningMode instance).

    Raises:
        ValueError: If the mode is not recognized or set has no cards.
    """
    if mode not in LEARNING_MODES:
        raise ValueError(
            f"Unknown mode '{mode}'. Available: {list(LEARNING_MODES.keys())}"
        )

    # Get cards in the set (optionally restricted to selected IDs)
    cards_query = db.query(Card).filter(Card.set_id == set_id)
    if card_ids is not None:
        unique_ids = list(dict.fromkeys(card_ids))
        if not unique_ids:
            raise ValueError("Cannot start session: no card IDs provided.")
        cards_query = cards_query.filter(Card.id.in_(unique_ids))
        cards = cards_query.all()
        if len(cards) != len(unique_ids):
            raise ValueError(
                "Cannot start session: some selected cards are invalid for this set."
            )
    else:
        cards = cards_query.all()

    if not cards:
        raise ValueError("Cannot start session: set has no cards.")

    # Create the session record (total_cards is finalized after mode selection).
    session = LearningSession(
        set_id=set_id,
        mode=mode,
        total_cards=0,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    # Initialize the learning mode
    mode_class = LEARNING_MODES[mode]
    mode_instance = mode_class(db=db, session_id=session.id, cards=cards)
    if (
        mode == "leitner"
        and max_new_cards is not None
        and hasattr(mode_instance, "max_new_cards")
    ):
        setattr(mode_instance, "max_new_cards", max_new_cards)
    selected_card_ids = mode_instance.get_cards()
    session.total_cards = len(selected_card_ids)
    db.commit()
    db.refresh(session)

    # Store in active sessions
    _active_sessions[session.id] = mode_instance

    return session, mode_instance


def get_active_session(session_id: int) -> BaseLearningMode | None:
    """Retrieve an active learning session by ID."""
    return _active_sessions.get(session_id)


def finish_session(db: Session, session_id: int) -> LearningSession | None:
    """
    Finalize a learning session and compute the score.

    Removes the session from active memory and updates
    the database record with results and end time.
    """
    mode_instance = _active_sessions.pop(session_id, None)
    if not mode_instance:
        return None

    session = db.get(LearningSession, session_id)
    if not session:
        return None
    session.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)

    # Compute score
    total = session.correct + session.incorrect
    session.score = (
        round((session.correct / total) * 100, 1) if total > 0 else 0.0
    )

    db.commit()
    db.refresh(session)
    return session
