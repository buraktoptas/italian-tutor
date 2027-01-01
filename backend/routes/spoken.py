import base64
import binascii

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from pydantic import (
    BaseModel,
    Field,
    ValidationError,
)

from ..models.spoken_exercise import (
    SpokenExerciseTask,
    SpokenExerciseType,
)
from ..services.analysis_runner import (
    analysis_runner,
)
from ..services.conversation_analyzer import (
    AnalysisValidationError,
)
from ..services.pronunciation_memory import (
    pronunciation_memory,
)
from ..services.spoken_audio import (
    spoken_audio,
)
from ..services.spoken_batch_service import (
    spoken_batch_service,
)
from ..services.spoken_exercise_storage import (
    spoken_exercise_storage,
)
from ..services.spoken_review_service import (
    spoken_review_service,
)
from ..services.speaking_practice import (
    speaking_practice,
)
from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    Query,
)

router = APIRouter(
    prefix="/api/spoken",
    tags=["spoken"],
)


MAX_REQUEST_BYTES = 3 * 1024 * 1024

MAX_AUDIO_BASE64_CHARS = 2_700_000


class SpokenUploadRequest(BaseModel):
    task: SpokenExerciseTask

    audio_base64: str = Field(
        min_length=1,
        max_length=MAX_AUDIO_BASE64_CHARS,
    )


class SpokenBatchRequest(BaseModel):
    attempt_ids: list[str] = Field(
        min_length=2,
        max_length=5,
    )


def raise_review_error(error):
    if (
        isinstance(error, ValueError)
        and str(error) == "Spoken attempt not found"
    ):
        raise HTTPException(
            status_code=404,
            detail="Spoken attempt not found",
        ) from error

    if (
        isinstance(error, RuntimeError)
        and str(error)
        == "Another AI task is already running"
    ):
        raise HTTPException(
            status_code=409,
            detail="Another AI task is already running",
        ) from error

    error_type, message, retryable = (
        analysis_runner.classify_error(
            error
        )
    )

    status_codes = {
        "quota_exceeded": 429,
        "server_unavailable": 503,
        "server_error": 503,
        "timeout": 504,
        "connection_error": 503,
        "invalid_input": 422,
        "invalid_request": 502,
        "analysis_validation_error": 502,
        "invalid_response": 502,
        "authentication_error": 502,
        "permission_denied": 502,
        "resource_not_found": 502,
        "api_error": 502,
    }

    raise HTTPException(
        status_code=status_codes.get(
            error_type,
            500,
        ),
        detail={
            "type": error_type,
            "message": message,
            "retryable": retryable,
        },
    ) from error


def get_attempt_or_error(
    attempt_id,
):
    try:
        return spoken_exercise_storage.get_attempt(
            attempt_id
        )

    except ValueError as error:
        status_code = (
            404
            if str(error)
            == "Spoken attempt not found"
            else 422
            if str(error)
            == "Invalid spoken attempt ID"
            else 500
        )

        raise HTTPException(
            status_code=status_code,
            detail="Spoken attempt unavailable",
        ) from error


def save_recording(
    task,
    audio_data,
):
    with TemporaryDirectory() as directory:
        path = (
            Path(directory)
            / "recording.wav"
        )

        path.write_bytes(
            audio_data
        )

        return (
            spoken_exercise_storage.create_attempt(
                task,
                path,
            )
        )


@router.get("/memory")
def get_memory():
    return pronunciation_memory.get_summary()


@router.get("/attempts")
def list_attempts(
    exercise_type: SpokenExerciseType | None = None,
):
    attempts = (
        spoken_exercise_storage.list_attempts(
            exercise_type=exercise_type
        )
    )

    return [
        attempt.model_dump(
            mode="json"
        )
        for attempt in attempts
    ]


@router.post(
    "/attempts",
    status_code=201,
)
async def create_attempt(
    request: Request,
):
    body = bytearray()

    async for chunk in request.stream():
        if (
            len(body) + len(chunk)
            > MAX_REQUEST_BYTES
        ):
            raise HTTPException(
                status_code=413,
                detail="Recording request is too large",
            )

        body.extend(chunk)

    try:
        payload = (
            SpokenUploadRequest.model_validate_json(
                bytes(body)
            )
        )

    except ValidationError as error:
        raise HTTPException(
            status_code=422,
            detail="Invalid recording request",
        ) from error

    try:
        audio_data = base64.b64decode(
            payload.audio_base64,
            validate=True,
        )

    except (
        binascii.Error,
        ValueError,
    ) as error:
        raise HTTPException(
            status_code=422,
            detail="Invalid Base64 audio",
        ) from error

    size_limit = spoken_audio.get_size_limit(
        payload.task.exercise_type.value
    )

    if len(audio_data) > size_limit:
        raise HTTPException(
            status_code=413,
            detail="Audio file is too large",
        )

    try:
        return await run_in_threadpool(
            save_recording,
            payload.task,
            audio_data,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error


@router.get("/attempts/{attempt_id}")
def get_attempt(
    attempt_id: str,
):
    attempt = get_attempt_or_error(
        attempt_id
    )

    review = spoken_review_service.get_review(
        attempt_id
    )

    return {
        "attempt": attempt.model_dump(
            mode="json"
        ),
        "review": (
            review.model_dump(
                mode="json"
            )
            if review is not None
            else None
        ),
    }


@router.get(
    "/attempts/{attempt_id}/audio"
)
def get_audio(
    attempt_id: str,
):
    get_attempt_or_error(
        attempt_id
    )

    try:
        path = (
            spoken_exercise_storage.get_audio_path(
                attempt_id
            )
        )

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail="Spoken recording not found",
        ) from error

    return FileResponse(
        path=path,
        media_type="audio/wav",
    )


@router.post(
    "/attempts/{attempt_id}/review"
)
def review_attempt(
    attempt_id: str,
):
    get_attempt_or_error(
        attempt_id
    )

    try:
        return spoken_review_service.review_attempt(
            attempt_id
        )

    except Exception as error:
        raise_review_error(
            error
        )


@router.post("/batch")
def review_batch(
    payload: SpokenBatchRequest,
):
    try:
        return spoken_batch_service.review_attempts(
            payload.attempt_ids
        )

    except Exception as error:
        raise_review_error(
            error
        )
        
@router.get("/suggestions")
def get_suggestions(
    exercise_type: SpokenExerciseType,
    limit: int = Query(
        default=8,
        ge=1,
        le=20,
    ),
):
    try:
        suggestions = (
            speaking_practice.build_suggestions(
                exercise_type=exercise_type,
                limit=limit,
            )
        )

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return [
        suggestion.model_dump(mode="json")
        for suggestion in suggestions
    ]