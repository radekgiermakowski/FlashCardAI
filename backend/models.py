"""
SQLAlchemy ORM models for the AI Flashcards application.

Models:
    - FlashcardSet: A named collection of flashcards.
    - Card: An individual flashcard with phrase, explanation, and image.
    - LearningSession: Tracks a user's study session with score data.
    - QuizSession / QuizQuestion / QuizAnswer: Mixed Quiz mode data.

    Relationships use cascade deletes so removing a set cleans up
all associated cards, sessions, and quiz data automatically.
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database import Base


def _utcnow():
    """Return current UTC time (timezone-aware)."""
    return datetime.now(timezone.utc)


class FlashcardSet(Base):
    """
    A named collection of flashcards.

    Attributes:
        id: Primary key.
        name: Display name of the set.
        description: Optional longer description.
        color: Hex color string for UI theming.
        created_at: Timestamp of creation.
        updated_at: Timestamp of last modification.
        cards: Relationship to child Card objects.
        sessions: Relationship to child LearningSession objects.
        quiz_sessions: Relationship to child QuizSession objects.
    """

    __tablename__ = "sets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, default="")
    color = Column(String(7), default="#6366f1")
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    # Relationships — cascade delete cards and sessions with the set
    cards = relationship(
        "Card",
        back_populates="flashcard_set",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    sessions = relationship(
        "LearningSession",
        back_populates="flashcard_set",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    learning_progresses = relationship(
        "LearningProgress",
        back_populates="flashcard_set",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    quiz_sessions = relationship(
        "QuizSession",
        back_populates="flashcard_set",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self):
        return f"<FlashcardSet(id={self.id}, name='{self.name}')>"


class Card(Base):
    """
    An individual flashcard within a set.

    Attributes:
        id: Primary key.
        set_id: Foreign key to the parent set.
        phrase: The English phrase to learn.
        polish_meaning: Optional short Polish translation.
        explanation: AI-generated or user-provided explanation.
        example_sentence: AI-generated example usage.
        image_url: Path to the associated image file.
        is_custom_explanation: True if user provided the explanation.
        leitner_box: Current Leitner box (1–5) for spaced repetition.
        next_review: When the card is next due for review.
        times_correct: Cumulative correct answer count.
        times_incorrect: Cumulative incorrect answer count.
        created_at: Timestamp of creation.
        updated_at: Timestamp of last modification.
    """

    __tablename__ = "cards"

    id = Column(Integer, primary_key=True, autoincrement=True)
    set_id = Column(
        Integer,
        ForeignKey("sets.id", ondelete="CASCADE"),
        nullable=False,
    )
    phrase = Column(Text, nullable=False)
    polish_meaning = Column(Text, default="")
    explanation = Column(Text, nullable=False)
    example_sentence = Column(Text, nullable=False)
    image_url = Column(Text, default="")
    is_custom_explanation = Column(Boolean, default=False)

    # Leitner spaced-repetition fields
    leitner_box = Column(Integer, default=1)
    next_review = Column(DateTime, default=_utcnow)

    # Performance tracking
    times_correct = Column(Integer, default=0)
    times_incorrect = Column(Integer, default=0)

    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    # Relationship back to parent set
    flashcard_set = relationship("FlashcardSet", back_populates="cards")
    progress_cards = relationship(
        "LearningProgressCard",
        back_populates="card",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self):
        return f"<Card(id={self.id}, phrase='{self.phrase[:30]}')>"


class LearningSession(Base):
    """
    Records a single study session for analytics.

    Attributes:
        id: Primary key.
        set_id: Foreign key to the studied set.
        mode: Learning mode ('leitner' or 'random_loop').
        total_cards: Number of cards in the session.
        correct: Number of correct answers.
        incorrect: Number of incorrect answers.
        score: Percentage score (0.0–100.0).
        started_at: When the session began.
        finished_at: When the session ended (null if in progress).
    """

    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    set_id = Column(
        Integer,
        ForeignKey("sets.id", ondelete="CASCADE"),
        nullable=False,
    )
    mode = Column(String(20), nullable=False)
    progress_id = Column(
        Integer,
        ForeignKey("learning_progress.id", ondelete="SET NULL"),
        nullable=True,
    )
    total_cards = Column(Integer, default=0)
    correct = Column(Integer, default=0)
    incorrect = Column(Integer, default=0)
    score = Column(Float, default=0.0)
    started_at = Column(DateTime, default=_utcnow)
    finished_at = Column(DateTime, nullable=True)

    # Relationship back to parent set
    flashcard_set = relationship(
        "FlashcardSet", back_populates="sessions"
    )
    learning_progress = relationship(
        "LearningProgress", back_populates="sessions"
    )

    def __repr__(self):
        return (
            f"<LearningSession(id={self.id}, mode='{self.mode}', "
            f"score={self.score})>"
        )


class LearningProgress(Base):
    """
    Persistent learning progress per set and mode.

    For Random Loop 2.0 this stores subset/chunk progression and
    enables resuming after backend restarts.
    """

    __tablename__ = "learning_progress"
    __table_args__ = (
        UniqueConstraint("set_id", "mode", name="uq_learning_progress_set_mode"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    set_id = Column(
        Integer,
        ForeignKey("sets.id", ondelete="CASCADE"),
        nullable=False,
    )
    mode = Column(String(20), nullable=False, default="random_loop")
    status = Column(String(20), nullable=False, default="in_progress")
    subset_size = Column(Integer, nullable=False, default=30)
    strategy = Column(String(20), nullable=False, default="hybrid")
    mastery_rule = Column(String(32), nullable=False, default="one_correct")
    active_subset_index = Column(Integer, nullable=False, default=0)
    active_round = Column(Integer, nullable=False, default=0)
    current_card_id = Column(Integer, nullable=True)
    cards_total = Column(Integer, nullable=False, default=0)
    cards_mastered_total = Column(Integer, nullable=False, default=0)
    cards_remaining_total = Column(Integer, nullable=False, default=0)
    started_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)
    finished_at = Column(DateTime, nullable=True)

    flashcard_set = relationship("FlashcardSet", back_populates="learning_progresses")
    cards = relationship(
        "LearningProgressCard",
        back_populates="progress",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    sessions = relationship("LearningSession", back_populates="learning_progress")

    def __repr__(self):
        return (
            f"<LearningProgress(id={self.id}, set_id={self.set_id}, "
            f"mode='{self.mode}', status='{self.status}')>"
        )


class LearningProgressCard(Base):
    """Per-card state for a LearningProgress."""

    __tablename__ = "learning_progress_cards"
    __table_args__ = (
        UniqueConstraint(
            "progress_id",
            "card_id",
            name="uq_learning_progress_cards_progress_card",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    progress_id = Column(
        Integer,
        ForeignKey("learning_progress.id", ondelete="CASCADE"),
        nullable=False,
    )
    card_id = Column(
        Integer,
        ForeignKey("cards.id", ondelete="CASCADE"),
        nullable=False,
    )
    stage = Column(String(20), nullable=False, default="pending")
    subset_index = Column(Integer, nullable=True)
    round_seen = Column(Boolean, nullable=False, default=False)
    round_failed = Column(Boolean, nullable=False, default=False)
    round_order = Column(Integer, nullable=True)
    success_count = Column(Integer, nullable=False, default=0)
    fail_count = Column(Integer, nullable=False, default=0)
    last_answer_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    progress = relationship("LearningProgress", back_populates="cards")
    card = relationship("Card", back_populates="progress_cards")

    def __repr__(self):
        return (
            f"<LearningProgressCard(progress_id={self.progress_id}, "
            f"card_id={self.card_id}, stage='{self.stage}')>"
        )


class QuizSession(Base):
    """
    Records a single Mixed Quiz session.

    Stores scoring and configuration metadata for a generated quiz.
    """

    __tablename__ = "quiz_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    set_id = Column(
        Integer,
        ForeignKey("sets.id", ondelete="CASCADE"),
        nullable=False,
    )
    mode = Column(String(20), default="mixed_quiz", nullable=False)
    total_questions = Column(Integer, default=0)
    correct = Column(Integer, default=0)
    incorrect = Column(Integer, default=0)
    points = Column(Integer, default=0)
    max_points = Column(Integer, default=0)
    status = Column(String(20), default="in_progress", nullable=False)
    apply_to_leitner = Column(Boolean, default=True)
    config_json = Column(Text, default="{}")
    started_at = Column(DateTime, default=_utcnow)
    finished_at = Column(DateTime, nullable=True)

    flashcard_set = relationship("FlashcardSet", back_populates="quiz_sessions")
    questions = relationship(
        "QuizQuestion",
        back_populates="quiz_session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    answers = relationship(
        "QuizAnswer",
        back_populates="quiz_session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self):
        return (
            f"<QuizSession(id={self.id}, set_id={self.set_id}, "
            f"status='{self.status}', points={self.points}/{self.max_points})>"
        )


class QuizQuestion(Base):
    """Generated quiz question tied to one card and one session."""

    __tablename__ = "quiz_questions"
    __mapper_args__ = {"confirm_deleted_rows": False}

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(
        Integer,
        ForeignKey("quiz_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    card_id = Column(
        Integer,
        ForeignKey("cards.id", ondelete="CASCADE"),
        nullable=False,
    )
    position = Column(Integer, nullable=False)
    question_type = Column(String(32), nullable=False)
    prompt = Column(Text, nullable=False)
    options_json = Column(Text, default="[]")
    correct_answer = Column(Text, nullable=False)
    accepted_answers_json = Column(Text, default="[]")
    feedback = Column(Text, default="")
    difficulty = Column(Integer, default=3)
    points = Column(Integer, default=1)

    answered = Column(Boolean, default=False)
    user_answer = Column(Text, nullable=True)
    is_correct = Column(Boolean, nullable=True)
    answer_warning = Column(Text, default="")
    answered_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    quiz_session = relationship("QuizSession", back_populates="questions")
    answers = relationship(
        "QuizAnswer",
        back_populates="quiz_question",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self):
        return (
            f"<QuizQuestion(id={self.id}, session_id={self.session_id}, "
            f"type='{self.question_type}', position={self.position})>"
        )


class QuizAnswer(Base):
    """User answer history for quiz analytics and review."""

    __tablename__ = "quiz_answers"
    __mapper_args__ = {"confirm_deleted_rows": False}

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(
        Integer,
        ForeignKey("quiz_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_id = Column(
        Integer,
        ForeignKey("quiz_questions.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_answer = Column(Text, default="")
    normalized_answer = Column(Text, default="")
    is_correct = Column(Boolean, default=False)
    answer_warning = Column(Text, default="")
    points_awarded = Column(Integer, default=0)
    latency_ms = Column(Integer, nullable=True)
    answered_at = Column(DateTime, default=_utcnow)

    quiz_session = relationship("QuizSession", back_populates="answers")
    quiz_question = relationship("QuizQuestion", back_populates="answers")

    def __repr__(self):
        return (
            f"<QuizAnswer(id={self.id}, question_id={self.question_id}, "
            f"correct={self.is_correct})>"
        )
