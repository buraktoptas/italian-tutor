from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel

from ..models.vocabulary_review import ReviewRating
from ..services.vocabulary_memory import (
    vocabulary_memory,
)
from ..services.vocabulary_review import (
    vocabulary_review,
)


router = APIRouter(
    prefix="/api/vocabulary",
    tags=["vocabulary"],
)


CardId = Annotated[
    str,
    Path(pattern=r"^[a-f0-9]{64}$"),
]


class VocabularyReviewRequest(BaseModel):
    rating: ReviewRating

    review_id: UUID


def serialize_state(state, include_history=False):
    if state is None:
        return None

    data = state.model_dump(
        mode="json",
        exclude=(
            set()
            if include_history
            else {"reviews"}
        ),
    )

    data.update({
        "review_count": state.review_count,
        "lapse_count": state.lapse_count,
        "interval_seconds": state.interval_seconds,
        "due_at": (
            state.due_at.isoformat()
            if state.due_at is not None
            else None
        ),
    })

    return data


def serialize_card(card, state=None):
    if (
        state is None
        or state.latest_review is None
    ):
        status = "new"

    elif vocabulary_review.is_due(state):
        status = "due"

    else:
        status = "scheduled"

    return {
        "card_id": card.card_id,
        "expression": card.expression,
        "meanings_tr": card.meanings_tr,
        "examples_it": card.examples_it,
        "related_expressions": (
            card.related_expressions
        ),
        "session_count": card.session_count,
        "observation_count": (
            card.observation_count
        ),
        "status": status,
        "study": serialize_state(state),
    }


def require_card(card_id):
    memory = vocabulary_memory.build_memory()

    card = memory.get_card(
        card_id
    )

    if card is None:
        raise HTTPException(
            status_code=404,
            detail="Vocabulary card not found",
        )

    return card


@router.get("/summary")
def get_summary():
    return vocabulary_review.get_summary()


@router.get("/cards")
def list_cards():
    memory = vocabulary_memory.build_memory()

    return [
        serialize_card(
            card,
            vocabulary_review.get_state(
                card.card_id
            ),
        )
        for card in memory.cards
    ]


@router.get("/queue")
def get_queue(
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
    new_limit: int = Query(
        default=10,
        ge=0,
        le=100,
    ),
):
    queue = vocabulary_review.get_queue(
        limit=limit,
        new_limit=new_limit,
    )

    return [
        serialize_card(
            item["card"],
            item["state"],
        )
        for item in queue
    ]


@router.get("/cards/{card_id}")
def get_card(card_id: CardId):
    card = require_card(card_id)

    state = vocabulary_review.get_state(
        card_id
    )

    data = serialize_card(
        card,
        state,
    )

    data["observations"] = [
        item.model_dump(mode="json")
        for item in card.observations
    ]

    data["study"] = serialize_state(
        state,
        include_history=True,
    )

    return data


@router.post("/cards/{card_id}/review")
def submit_review(
    card_id: CardId,
    payload: VocabularyReviewRequest,
):
    try:
        state = vocabulary_review.submit_review(
            card_id=card_id,
            rating=payload.rating,
            review_id=str(payload.review_id),
        )

    except ValueError as error:
        status_codes = {
            "Vocabulary card not found": 404,
            "Vocabulary card is not due": 409,
            "Conflicting review rating": 409,
            "Invalid review ID": 422,
            "Invalid vocabulary card ID": 422,
        }

        status_code = status_codes.get(
            str(error)
        )

        if status_code is None:
            raise

        raise HTTPException(
            status_code=status_code,
            detail=str(error),
        ) from error

    return serialize_state(
        state,
        include_history=True,
    )