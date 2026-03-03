"""
Import / Export router for flashcard sets.

Export: Downloads a set and all its cards as a JSON file.
Import: Uploads a JSON file to create a new set with cards.

The JSON format is designed to be portable and human-readable
so users can share sets easily.
"""

import json

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from database import get_db
from models import Card, FlashcardSet
from schemas import ExportCardData, ExportSetData, ImportResponse

router = APIRouter(prefix="/api", tags=["Import/Export"])


@router.get("/export/{set_id}")
def export_set(set_id: int, db: Session = Depends(get_db)):
    """
    Export a flashcard set and all its cards as a JSON download.

    The exported file can be imported on another instance
    to recreate the set and its cards.
    """
    flashcard_set = db.query(FlashcardSet).get(set_id)
    if not flashcard_set:
        raise HTTPException(status_code=404, detail="Set not found")

    # Build export data
    export_data = ExportSetData(
        name=flashcard_set.name,
        description=flashcard_set.description,
        color=flashcard_set.color,
        cards=[
            ExportCardData(
                phrase=card.phrase,
                polish_meaning=card.polish_meaning or "",
                explanation=card.explanation,
                example_sentence=card.example_sentence,
                image_url=card.image_url,
                is_custom_explanation=card.is_custom_explanation,
            )
            for card in flashcard_set.cards
        ],
    )

    # Return as a downloadable JSON response
    return JSONResponse(
        content=export_data.model_dump(),
        headers={
            "Content-Disposition": (
                f'attachment; filename="{flashcard_set.name}.json"'
            ),
        },
    )


@router.post("/import", response_model=ImportResponse, status_code=201)
async def import_set(file: UploadFile, db: Session = Depends(get_db)):
    """
    Import a flashcard set from a JSON file.

    Creates a new set and populates it with the cards
    from the uploaded file. Learning progress (Leitner box,
    review dates) is reset for the imported cards.
    """
    # Validate file type
    if not file.filename or not file.filename.endswith(".json"):
        raise HTTPException(
            status_code=400,
            detail="File must be a .json file",
        )

    try:
        content = await file.read()
        data = json.loads(content.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid JSON file",
        )

    # Validate required fields
    if "name" not in data or "cards" not in data:
        raise HTTPException(
            status_code=400,
            detail="JSON must contain 'name' and 'cards' fields",
        )

    # Create the set
    new_set = FlashcardSet(
        name=data["name"],
        description=data.get("description", ""),
        color=data.get("color", "#6366f1"),
    )
    db.add(new_set)
    db.flush()  # Get the set ID without committing

    # Create cards
    cards_created = 0
    for card_data in data["cards"]:
        card = Card(
            set_id=new_set.id,
            phrase=card_data.get("phrase", ""),
            polish_meaning=card_data.get("polish_meaning", ""),
            explanation=card_data.get("explanation", ""),
            example_sentence=card_data.get("example_sentence", ""),
            image_url=card_data.get("image_url", ""),
            is_custom_explanation=card_data.get(
                "is_custom_explanation", False
            ),
        )
        db.add(card)
        cards_created += 1

    db.commit()
    db.refresh(new_set)

    return ImportResponse(
        set_id=new_set.id,
        name=new_set.name,
        cards_imported=cards_created,
    )
