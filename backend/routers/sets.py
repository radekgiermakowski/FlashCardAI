"""
Flashcard Set CRUD router.

Provides endpoints for creating, reading, updating, and deleting
flashcard sets. Each set is a named collection of flashcards.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import FlashcardSet
from schemas import SetCreate, SetDetailResponse, SetResponse, SetUpdate

router = APIRouter(prefix="/api/sets", tags=["Sets"])


@router.get("/", response_model=list[SetResponse])
@router.get("", response_model=list[SetResponse], include_in_schema=False)
def list_sets(db: Session = Depends(get_db)):
    """
    List all flashcard sets with their card counts.

    Returns sets ordered by most recently updated.
    """
    sets = (
        db.query(FlashcardSet)
        .order_by(FlashcardSet.updated_at.desc())
        .all()
    )
    return [
        SetResponse(
            id=s.id,
            name=s.name,
            description=s.description,
            color=s.color,
            card_count=len(s.cards),
            created_at=s.created_at,
            updated_at=s.updated_at,
        )
        for s in sets
    ]


@router.post("/", response_model=SetResponse, status_code=201)
@router.post("", response_model=SetResponse, status_code=201,
             include_in_schema=False)
def create_set(data: SetCreate, db: Session = Depends(get_db)):
    """Create a new flashcard set."""
    new_set = FlashcardSet(
        name=data.name,
        description=data.description,
        color=data.color,
    )
    db.add(new_set)
    db.commit()
    db.refresh(new_set)

    return SetResponse(
        id=new_set.id,
        name=new_set.name,
        description=new_set.description,
        color=new_set.color,
        card_count=0,
        created_at=new_set.created_at,
        updated_at=new_set.updated_at,
    )


@router.get("/{set_id}", response_model=SetDetailResponse)
def get_set(set_id: int, db: Session = Depends(get_db)):
    """Get a flashcard set with all its cards."""
    flashcard_set = db.query(FlashcardSet).get(set_id)
    if not flashcard_set:
        raise HTTPException(status_code=404, detail="Set not found")

    return SetDetailResponse(
        id=flashcard_set.id,
        name=flashcard_set.name,
        description=flashcard_set.description,
        color=flashcard_set.color,
        card_count=len(flashcard_set.cards),
        created_at=flashcard_set.created_at,
        updated_at=flashcard_set.updated_at,
        cards=flashcard_set.cards,
    )


@router.put("/{set_id}", response_model=SetResponse)
def update_set(
    set_id: int, data: SetUpdate, db: Session = Depends(get_db)
):
    """Update a flashcard set's name, description, or color."""
    flashcard_set = db.query(FlashcardSet).get(set_id)
    if not flashcard_set:
        raise HTTPException(status_code=404, detail="Set not found")

    # Only update fields that were provided
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(flashcard_set, field, value)

    db.commit()
    db.refresh(flashcard_set)

    return SetResponse(
        id=flashcard_set.id,
        name=flashcard_set.name,
        description=flashcard_set.description,
        color=flashcard_set.color,
        card_count=len(flashcard_set.cards),
        created_at=flashcard_set.created_at,
        updated_at=flashcard_set.updated_at,
    )


@router.delete("/{set_id}", status_code=204)
def delete_set(set_id: int, db: Session = Depends(get_db)):
    """Delete a flashcard set and all its cards (cascade)."""
    flashcard_set = db.query(FlashcardSet).get(set_id)
    if not flashcard_set:
        raise HTTPException(status_code=404, detail="Set not found")

    db.delete(flashcard_set)
    db.commit()
    return None
