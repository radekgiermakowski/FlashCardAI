"""
Flashcard CRUD and AI generation router.

Provides endpoints for creating, updating, deleting flashcards,
and previewing AI-generated content before saving.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from models import Card, FlashcardSet
from schemas import (
    AIGenerateRequest,
    AIGenerateResponse,
    CardCreate,
    CardResponse,
    CardSearchResponse,
    CardUpdate,
)
from services.ai_image import generate_image
from services.ai_text import generate_flashcard_content

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cards", tags=["Cards"])


@router.get("/search", response_model=list[CardSearchResponse])
def search_cards(
    q: str = Query(
        ...,
        min_length=1,
        max_length=255,
        description="Phrase fragment to search across all cards.",
    ),
    db: Session = Depends(get_db),
):
    """Search cards by phrase across all existing sets."""
    phrase = q.strip()
    if not phrase:
        return []

    rows = (
        db.query(Card, FlashcardSet.name.label("set_name"))
        .join(FlashcardSet, Card.set_id == FlashcardSet.id)
        .filter(Card.phrase.ilike(f"%{phrase}%"))
        .order_by(Card.updated_at.desc(), Card.id.desc())
        .limit(50)
        .all()
    )

    return [
        CardSearchResponse(
            id=card.id,
            set_id=card.set_id,
            set_name=set_name,
            phrase=card.phrase,
            explanation=card.explanation,
            example_sentence=card.example_sentence,
        )
        for card, set_name in rows
    ]


@router.post("/generate", response_model=AIGenerateResponse)
async def generate_preview(data: AIGenerateRequest):
    """
    Generate AI content for a phrase without saving.

    Returns explanation, example sentence, and image URL.
    The frontend uses this response to create a card via POST /.
    """
    try:
        text_result = await generate_flashcard_content(
            phrase=data.phrase,
            custom_explanation=data.custom_explanation,
            include_polish_meaning=data.include_polish_meaning,
        )
    except RuntimeError as exc:
        logger.error("AI text generation failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"AI text generation unavailable: {exc}",
        )

    # Generate image only if explicitly requested by the user
    image_url = ""
    if data.generate_image:
        image_url = await generate_image(data.phrase)

    return AIGenerateResponse(
        phrase=data.phrase,
        polish_meaning=text_result.get("polish_meaning", ""),
        explanation=text_result["explanation"],
        example_sentence=text_result["example_sentence"],
        image_url=image_url,
    )


@router.post("/", response_model=CardResponse, status_code=201)
@router.post("", response_model=CardResponse, status_code=201,
             include_in_schema=False)
async def create_card(data: CardCreate, db: Session = Depends(get_db)):
    """
    Create a new flashcard.

    If explanation + example_sentence are provided (pre-generated
    from /generate), the card is saved directly — no AI call.
    Otherwise, AI generates the content first (slow ~120s).
    """
    # Verify the set exists
    flashcard_set = db.query(FlashcardSet).get(data.set_id)
    if not flashcard_set:
        raise HTTPException(status_code=404, detail="Set not found")

    # Use pre-generated content if available, skip AI call
    if data.explanation and data.example_sentence:
        explanation = data.explanation
        example_sentence = data.example_sentence
        polish_meaning = (data.polish_meaning or "").strip()
        # Compress image data URL for DB storage (if provided)
        raw_image = data.image_url or ""
        if raw_image.startswith("data:image"):
            from services.ai_image import compress_image_data_url
            image_url = compress_image_data_url(raw_image)
        else:
            image_url = raw_image
    else:
        # Fallback: call AI (slow ~120s)
        try:
            text_result = await generate_flashcard_content(
                phrase=data.phrase,
                custom_explanation=data.custom_explanation,
                include_polish_meaning=data.include_polish_meaning,
            )
        except RuntimeError as exc:
            logger.error("AI text generation failed: %s", exc)
            raise HTTPException(
                status_code=503,
                detail=f"AI text generation unavailable: {exc}",
            )
        explanation = text_result["explanation"]
        example_sentence = text_result["example_sentence"]
        polish_meaning = text_result.get("polish_meaning", "")
        image_url = await generate_image(data.phrase)

    # Create the card — instant DB insert
    new_card = Card(
        set_id=data.set_id,
        phrase=data.phrase,
        polish_meaning=polish_meaning,
        explanation=explanation,
        example_sentence=example_sentence,
        image_url=image_url,
        is_custom_explanation=data.custom_explanation is not None,
    )
    db.add(new_card)
    db.commit()
    db.refresh(new_card)

    return new_card


@router.put("/{card_id}", response_model=CardResponse)
def update_card(
    card_id: int, data: CardUpdate, db: Session = Depends(get_db)
):
    """Update a flashcard's content fields."""
    card = db.query(Card).get(card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")

    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(card, field, value)

    db.commit()
    db.refresh(card)
    return card


@router.delete("/{card_id}", status_code=204)
def delete_card(card_id: int, db: Session = Depends(get_db)):
    """Delete a flashcard by ID."""
    card = db.query(Card).get(card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")

    db.delete(card)
    db.commit()
    return None
