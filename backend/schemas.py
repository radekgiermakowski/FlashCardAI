"""
Pydantic schemas for request/response validation.

Organized by domain:
    - Set schemas: create, update, read
    - Card schemas: create, update, read, AI generation
    - Learning schemas: session start, answer, results
    - Import/Export schemas: data transfer formats

All schemas use Pydantic v2 style (model_config).
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, model_validator


# =============================================================================
# Flashcard Set Schemas
# =============================================================================

class SetCreate(BaseModel):
    """Schema for creating a new flashcard set."""
    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(default="")
    color: str = Field(default="#6366f1", pattern=r"^#[0-9a-fA-F]{6}$")


class SetUpdate(BaseModel):
    """Schema for updating an existing flashcard set."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    color: Optional[str] = Field(
        None, pattern=r"^#[0-9a-fA-F]{6}$"
    )


class SetResponse(BaseModel):
    """Schema for returning a flashcard set."""
    id: int
    name: str
    description: str
    color: str
    card_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SetDetailResponse(SetResponse):
    """Schema for returning a set with its cards."""
    cards: list["CardResponse"] = []


# =============================================================================
# Card Schemas
# =============================================================================

class CardCreate(BaseModel):
    """
    Schema for creating a new flashcard.

    When explanation and example_sentence are provided (from a
    prior /generate call), the backend saves them directly without
    calling the AI again. Otherwise, AI generates everything.
    """
    set_id: int
    phrase: str = Field(..., min_length=1)
    include_polish_meaning: bool = Field(
        default=False,
        description=(
            "If True and AI generation is needed, also generate a short "
            "Polish meaning."
        ),
    )
    polish_meaning: Optional[str] = Field(
        None,
        description="Optional short Polish meaning to save on the card.",
    )
    custom_explanation: Optional[str] = Field(
        None,
        description="User-provided explanation. If set, AI skips generating one.",
    )
    explanation: Optional[str] = Field(
        None,
        description="Pre-generated explanation (skips AI call if present).",
    )
    example_sentence: Optional[str] = Field(
        None,
        description="Pre-generated example (skips AI call if present).",
    )
    image_url: Optional[str] = Field(
        None,
        description="Pre-generated image URL (skips image gen if present).",
    )


class CardUpdate(BaseModel):
    """Schema for updating an existing flashcard."""
    phrase: Optional[str] = Field(None, min_length=1)
    polish_meaning: Optional[str] = None
    explanation: Optional[str] = None
    example_sentence: Optional[str] = None
    image_url: Optional[str] = None


class CardResponse(BaseModel):
    """Schema for returning a flashcard."""
    id: int
    set_id: int
    phrase: str
    polish_meaning: str = ""
    explanation: str
    example_sentence: str
    image_url: str
    is_custom_explanation: bool
    leitner_box: int
    next_review: datetime
    times_correct: int
    times_incorrect: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CardSearchResponse(BaseModel):
    """Schema for card search results across all sets."""
    id: int
    set_id: int
    set_name: str
    phrase: str
    explanation: str
    example_sentence: str


class AIGenerateRequest(BaseModel):
    """Schema for previewing AI-generated content before saving."""
    phrase: str = Field(..., min_length=1)
    custom_explanation: Optional[str] = None
    include_polish_meaning: bool = Field(
        default=False,
        description="If True, include a short Polish meaning in the preview.",
    )
    generate_image: bool = Field(
        default=False,
        description="If True, generate a mnemonic image via HF API.",
    )


class AIGenerateResponse(BaseModel):
    """Schema for AI-generated content preview."""
    phrase: str
    polish_meaning: str = ""
    explanation: str
    example_sentence: str
    image_url: str


# =============================================================================
# Learning Session Schemas
# =============================================================================

class SessionStartRequest(BaseModel):
    """Schema for starting a new learning session."""
    set_id: int
    mode: str = Field(
        ...,
        pattern=r"^(leitner|random_loop)$",
        description="Learning mode: 'leitner' or 'random_loop'",
    )
    card_ids: Optional[list[int]] = Field(
        default=None,
        min_length=1,
        description=(
            "Optional subset of cards to include in the session. "
            "Each card ID must belong to the given set."
        ),
    )
    max_new_cards: Optional[int] = Field(
        default=None,
        ge=1,
        le=50,
        description=(
            "Leitner+: max number of brand-new cards in one session. "
            "Ignored by random_loop mode."
        ),
    )
    subset_size: Optional[int] = Field(
        default=None,
        ge=1,
        le=200,
        description=(
            "Random Loop 2.0: target subset/chunk size for large sets. "
            "Ignored by leitner mode."
        ),
    )
    resume_if_exists: bool = Field(
        default=True,
        description=(
            "Random Loop 2.0: resume existing in-progress plan for this set."
        ),
    )
    reset_progress: bool = Field(
        default=False,
        description=(
            "Random Loop 2.0: reset existing progress and start from scratch."
        ),
    )
    subset_card_ids: Optional[list[int]] = Field(
        default=None,
        min_length=1,
        description=(
            "Random Loop 2.0: optional manual card selection for the next subset."
        ),
    )


class SessionStartResponse(BaseModel):
    """Schema returned when a session is created."""
    session_id: int
    mode: str
    total_cards: int
    first_card: Optional["LearningCardResponse"] = None
    progress_id: Optional[int] = None
    resumed: bool = False
    awaiting_next_subset: bool = False
    cards_total: int = 0
    cards_mastered_total: int = 0
    cards_remaining_total: int = 0
    current_subset_index: int = 0
    subset_cards_total: int = 0
    subset_cards_mastered: int = 0
    subset_cards_remaining: int = 0
    subset_size: int = 30


class AnswerRequest(BaseModel):
    """Schema for submitting an answer during a session."""
    card_id: int
    correct: Optional[bool] = Field(
        default=None,
        description=(
            "Legacy binary answer. True maps to 'good', "
            "False maps to 'again'."
        ),
    )
    rating: Optional[str] = Field(
        default=None,
        pattern=r"^(again|hard|good|easy)$",
        description=(
            "Leitner+ rating. Preferred over 'correct' when present."
        ),
    )

    @model_validator(mode="after")
    def validate_answer_input(self):
        if self.correct is None and self.rating is None:
            raise ValueError("Either 'rating' or 'correct' must be provided.")
        return self


class AnswerResponse(BaseModel):
    """Schema returned after submitting an answer."""
    rating: str
    correct: bool
    cards_remaining: int
    total_correct: int
    total_incorrect: int
    next_card: Optional["LearningCardResponse"] = None
    session_complete: bool = False
    subset_complete: bool = False
    awaiting_next_subset: bool = False
    plan_complete: bool = False
    progress_id: Optional[int] = None
    cards_total: int = 0
    cards_mastered_total: int = 0
    cards_remaining_total: int = 0
    current_subset_index: int = 0
    subset_cards_total: int = 0
    subset_cards_mastered: int = 0
    subset_cards_remaining: int = 0
    subset_size: int = 30


class LearningCardResponse(BaseModel):
    """Schema for a card presented during a learning session."""
    id: int
    phrase: str
    polish_meaning: str = ""
    explanation: str
    example_sentence: str
    image_url: str
    leitner_box: int

    model_config = {"from_attributes": True}


class SessionStateResponse(BaseModel):
    """Full session state snapshot for UI hydration/resume."""
    session_id: int
    set_id: int
    mode: str
    current_card: Optional["LearningCardResponse"] = None
    session_complete: bool = False
    total_correct: int = 0
    total_incorrect: int = 0
    score: float = 0.0
    progress_id: Optional[int] = None
    awaiting_next_subset: bool = False
    subset_complete: bool = False
    plan_complete: bool = False
    cards_total: int = 0
    cards_mastered_total: int = 0
    cards_remaining_total: int = 0
    current_subset_index: int = 0
    subset_cards_total: int = 0
    subset_cards_mastered: int = 0
    subset_cards_remaining: int = 0
    subset_size: int = 30


class SetLearningProgressResponse(BaseModel):
    """Progress summary for setup/resume cards."""
    set_id: int
    mode: str
    status: str
    session_id: Optional[int] = None
    progress_id: int
    awaiting_next_subset: bool = False
    plan_complete: bool = False
    cards_total: int = 0
    cards_mastered_total: int = 0
    cards_remaining_total: int = 0
    current_subset_index: int = 0
    subset_cards_total: int = 0
    subset_cards_mastered: int = 0
    subset_cards_remaining: int = 0
    subset_size: int = 30


class PendingCardResponse(BaseModel):
    """Single pending card item used in manual subset picker."""
    card_id: int
    phrase: str
    polish_meaning: str = ""


class PendingCardsResponse(BaseModel):
    """Paginated pending cards response for manual subset selection."""
    items: list[PendingCardResponse] = []
    total: int
    offset: int
    limit: int
    query: str = ""
    subset_size: int = 30


class NextSubsetRequest(BaseModel):
    """Activate next subset automatically or from selected card IDs."""
    card_ids: Optional[list[int]] = Field(default=None, min_length=1)
    subset_size: Optional[int] = Field(
        default=None,
        ge=1,
        le=200,
        description=(
            "Optional new subset size to apply for the next phase "
            "and persist for subsequent Random Loop subsets."
        ),
    )


class SessionResultsResponse(BaseModel):
    """Schema for final session results."""
    session_id: int
    mode: str
    total_cards: int
    correct: int
    incorrect: int
    score: float
    started_at: datetime
    finished_at: Optional[datetime] = None


class LeitnerScheduleResponse(BaseModel):
    """Schema for Leitner schedule info shown before starting a session."""
    set_id: int
    last_studied_at: Optional[datetime] = None
    next_recommended_at: Optional[datetime] = None


# =============================================================================
# Mixed Quiz Schemas
# =============================================================================

class QuizConfigResponse(BaseModel):
    """Quiz configuration limits exposed to frontend setup view."""
    max_question_count: int
    default_question_count: int
    supported_question_types: list[str]
    language: str = "en"
    timed_mode_supported: bool = False


class QuizQuestionResponse(BaseModel):
    """Question payload shown to the user (without hidden answers)."""
    id: int
    position: int
    total_questions: int
    card_id: int
    question_type: str
    prompt: str
    options: list[str] = []


class QuizStartRequest(BaseModel):
    """Request to create a new Mixed Quiz session."""
    set_id: int
    question_count: int = Field(default=10, ge=1, le=30)
    apply_to_leitner: bool = Field(
        default=True,
        description="If True, quiz results update card Leitner progress/stats.",
    )


class QuizStartResponse(BaseModel):
    """Response returned when quiz session is created."""
    session_id: int
    total_questions: int
    points: int
    max_points: int
    current_question: QuizQuestionResponse


class QuizAnswerRequest(BaseModel):
    """Answer submitted for one quiz question."""
    question_id: int
    answer: str = Field(..., min_length=1)
    latency_ms: Optional[int] = Field(default=None, ge=0)


class QuizAnswerResponse(BaseModel):
    """Immediate feedback after answering one quiz question."""
    is_correct: bool
    points_awarded: int
    total_points: int
    max_points: int
    warning: str = ""
    feedback: str
    correct_answer: str
    session_complete: bool
    remaining_questions: int
    next_question: Optional[QuizQuestionResponse] = None


class QuizWeakCardResponse(BaseModel):
    """Card stats used in post-quiz 'repeat these words' section."""
    card_id: int
    phrase: str
    incorrect_count: int
    attempts: int


class QuizResultsResponse(BaseModel):
    """Final quiz results and repeat recommendations."""
    session_id: int
    set_id: int
    total_questions: int
    correct: int
    incorrect: int
    points: int
    max_points: int
    score: float
    started_at: datetime
    finished_at: Optional[datetime] = None
    words_to_repeat: list[QuizWeakCardResponse] = []


# =============================================================================
# Import / Export Schemas
# =============================================================================

class ExportCardData(BaseModel):
    """Card data included in export files."""
    phrase: str
    polish_meaning: str = ""
    explanation: str
    example_sentence: str
    image_url: str
    is_custom_explanation: bool


class ExportSetData(BaseModel):
    """Complete set data for export."""
    name: str
    description: str
    color: str
    cards: list[ExportCardData]


class ImportResponse(BaseModel):
    """Response after importing a set."""
    set_id: int
    name: str
    cards_imported: int
