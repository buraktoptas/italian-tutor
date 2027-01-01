from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Query

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
)

from ..models.vocabulary_review import ReviewRating

from ..services.vocabulary_memory import (
    vocabulary_memory,
)

from ..services.vocabulary_review import (
    vocabulary_review,
)
import httpx

from google.genai import errors

from ..services.analysis_usage import (
    AnalysisQuotaError,
)

from ..services.conversation_analyzer import (
    AnalysisValidationError,
)

from ..services.vocabulary_enrichment_service import (
    VocabularyEnrichmentBusyError,
    VocabularyEnrichmentInputError,
    vocabulary_enrichment_service,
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


class VocabularyCreateRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid"
    )

    expression: str = Field(
        min_length=1,
        max_length=300,
    )

    meanings_tr: list[str] = Field(
        min_length=1,
        max_length=20,
    )

    examples_it: list[str] = Field(
        default_factory=list,
        max_length=20,
    )

    notes: str = Field(
        default="",
        max_length=4000,
    )

    favorite: bool = False


class VocabularyUpdateRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid"
    )

    manual_meanings_tr: list[str] | None = Field(
        default=None,
        min_length=1,
        max_length=20,
    )

    manual_examples_it: list[str] | None = Field(
        default=None,
        max_length=20,
    )

    notes: str | None = Field(
        default=None,
        max_length=4000,
    )

    favorite: bool | None = None

    archived: bool | None = None
    
class VocabularyEnrichRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid"
    )

    expression: str = Field(
        min_length=1,
        max_length=300,
    )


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
    if card.archived:
        status = "archived"

    elif (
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
        "manually_added": card.manually_added,
        "manual_meanings_tr": (
            card.manual_meanings_tr
        ),
        "manual_examples_it": (
            card.manual_examples_it
        ),
        "notes": card.notes,
        "favorite": card.favorite,
        "archived": card.archived,
        "status": status,
        "study": serialize_state(state),
        "enrichment": (
            card.enrichment.model_dump(
                mode="json"
            )
            if card.enrichment is not None
            else None
        ),
    }


def require_card(card_id):
    memory = vocabulary_memory.build_memory(
        include_archived=True
    )

    card = memory.get_card(card_id)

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
def list_cards(
    include_archived: bool = False,
):
    if include_archived:
        memory = vocabulary_memory.build_memory(
            include_archived=True
        )

    else:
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


@router.post("/cards", status_code=201)
def create_card(
    payload: VocabularyCreateRequest,
):
    try:
        card = vocabulary_memory.add_card(
            expression=payload.expression,
            meanings_tr=payload.meanings_tr,
            examples_it=payload.examples_it,
            notes=payload.notes,
            favorite=payload.favorite,
        )

    except ValidationError as error:
        raise HTTPException(
            status_code=422,
            detail="Invalid vocabulary values",
        ) from error

    except ValueError as error:
        status_code = (
            409
            if str(error)
            == "Vocabulary card already exists"
            else 422
        )

        raise HTTPException(
            status_code=status_code,
            detail=str(error),
        ) from error

    return serialize_card(
        card,
        vocabulary_review.get_state(
            card.card_id
        ),
    )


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


@router.patch("/cards/{card_id}")
def update_card(
    card_id: CardId,
    payload: VocabularyUpdateRequest,
):
    changes = payload.model_dump(
        exclude_unset=True
    )

    if not changes:
        raise HTTPException(
            status_code=422,
            detail="No vocabulary changes provided",
        )

    try:
        card = vocabulary_memory.update_card(
            card_id,
            **changes,
        )

    except ValidationError as error:
        raise HTTPException(
            status_code=422,
            detail="Invalid vocabulary values",
        ) from error

    except ValueError as error:
        status_code = (
            404
            if str(error)
            == "Vocabulary card not found"
            else 422
        )

        raise HTTPException(
            status_code=status_code,
            detail=str(error),
        ) from error

    return serialize_card(
        card,
        vocabulary_review.get_state(
            card.card_id
        ),
    )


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
    
@router.post("/enrich")
def enrich_vocabulary(
    payload: VocabularyEnrichRequest,
):
    try:
        card, created = (
            vocabulary_enrichment_service.enrich(
                payload.expression
            )
        )

    except VocabularyEnrichmentInputError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    except VocabularyEnrichmentBusyError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    except AnalysisQuotaError as error:
        raise HTTPException(
            status_code=429,
            detail="AI quota temporarily unavailable",
        ) from error

    except (
        AnalysisValidationError,
        ValidationError,
    ) as error:
        raise HTTPException(
            status_code=502,
            detail="Invalid AI vocabulary response",
        ) from error

    except (
        TimeoutError,
        httpx.TimeoutException,
    ) as error:
        raise HTTPException(
            status_code=504,
            detail="AI request timed out",
        ) from error

    except (
        ConnectionError,
        httpx.NetworkError,
    ) as error:
        raise HTTPException(
            status_code=503,
            detail="AI connection unavailable",
        ) from error

    except errors.APIError as error:
        status_code = {
            429: 429,
            503: 503,
            504: 504,
        }.get(error.code, 502)

        raise HTTPException(
            status_code=status_code,
            detail="AI service temporarily unavailable",
        ) from error

    return {
        "created": created,
        "card": serialize_card(
            card,
            vocabulary_review.get_state(
                card.card_id
            ),
        ),
    }