from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..services.analysis_runner import analysis_runner
from ..services.exercise_service import exercise_service
from ..services.learning_priority import learning_priority
from ..services.learning_topic_registry import (
    learning_topic_registry,
)
from ..services.lesson_service import lesson_service


router = APIRouter(
    prefix="/api/lessons",
    tags=["lessons"],
)


class LessonGenerationRequest(BaseModel):
    force: bool = Field(
        default=False,
        strict=True,
    )


class ExerciseAnswerRequest(BaseModel):
    exercise_index: int = Field(
        ge=0,
        strict=True,
    )

    answer: str = Field(
        min_length=1,
        max_length=2000,
    )


def require_topic(topic_id):
    topic = learning_topic_registry.get_topic(
        topic_id
    )

    if topic is None:
        raise HTTPException(
            status_code=404,
            detail="Learning topic not found",
        )

    return topic


def require_lesson(topic_id, lesson_id=None):
    require_topic(topic_id)

    lesson = lesson_service.get_lesson(
        topic_id,
        lesson_id,
    )

    if lesson is None:
        raise HTTPException(
            status_code=404,
            detail="Lesson not found",
        )

    return lesson


def require_attempt(
    topic_id,
    lesson_id,
    attempt_id,
):
    try:
        return exercise_service.get_attempt(
            topic_id,
            lesson_id,
            attempt_id,
        )

    except ValueError as error:
        if str(error) == "Exercise attempt not found":
            raise HTTPException(
                status_code=404,
                detail="Exercise attempt not found",
            ) from error

        raise


def public_lesson(lesson):
    data = lesson.model_dump(
        mode="json",
        exclude={
            "content": {
                "exercises": {
                    "__all__": {
                        "answers",
                        "explanation_tr",
                    },
                },
            },
        },
    )

    data["context"]["personalized"] = (
        lesson.context.personalized
    )

    return data


def raise_ai_error(error):
    busy_messages = {
        "Another AI analysis or lesson "
        "generation is already running",
        "Another AI task is already running",
    }

    if (
        isinstance(error, RuntimeError)
        and str(error) in busy_messages
    ):
        raise HTTPException(
            status_code=409,
            detail={
                "type": "ai_busy",
                "message": str(error),
                "retryable": True,
            },
        ) from error

    error_type, message, retryable = (
        analysis_runner.classify_error(error)
    )

    status_codes = {
        "quota_exceeded": 429,
        "server_unavailable": 503,
        "server_error": 503,
        "connection_error": 503,
        "timeout": 504,
        "analysis_validation_error": 502,
        "invalid_response": 502,
        "invalid_request": 502,
        "authentication_error": 502,
        "permission_denied": 502,
        "resource_not_found": 502,
        "api_error": 502,
        "invalid_input": 502,
        "storage_error": 500,
        "unexpected_error": 500,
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


@router.get("/topics")
def list_topics():
    topics = []

    for topic in learning_topic_registry.list_topics():
        data = topic.model_dump(
            mode="json"
        )

        data["lesson"] = (
            lesson_service.get_summary(
                topic.topic_id
            )
        )

        topics.append(data)

    return topics


@router.get("/recommendations")
def get_recommendations():
    plan = learning_priority.build_plan()

    return plan.model_dump(
        mode="json"
    )


@router.get("/topics/{topic_id}/summary")
def get_topic_summary(topic_id: str):
    require_topic(topic_id)

    return lesson_service.get_summary(
        topic_id
    )


@router.get("/topics/{topic_id}/history")
def get_lesson_history(topic_id: str):
    require_topic(topic_id)

    records = lesson_service.storage.list_lessons(
        topic_id
    )

    return [
        {
            "lesson_id": record.lesson_id,
            "created_at": record.created_at,
            "model": record.model,
            "title_it": record.content.title_it,
            "title_tr": record.content.title_tr,
            "personalized": (
                record.context.personalized
            ),
        }
        for record in records
    ]


@router.get("/topics/{topic_id}/latest")
def get_latest_lesson(topic_id: str):
    lesson = require_lesson(
        topic_id
    )

    return public_lesson(lesson)


@router.post("/topics/{topic_id}/generate")
def generate_lesson(
    topic_id: str,
    payload: LessonGenerationRequest,
):
    require_topic(topic_id)

    try:
        lesson = lesson_service.generate(
            topic_id,
            force=payload.force,
        )

    except Exception as error:
        raise_ai_error(error)

    return public_lesson(lesson)


@router.get("/topics/{topic_id}/{lesson_id}")
def get_lesson(
    topic_id: str,
    lesson_id: UUID,
):
    lesson = require_lesson(
        topic_id,
        str(lesson_id),
    )

    return public_lesson(lesson)


@router.get(
    "/topics/{topic_id}/{lesson_id}/progress"
)
def get_exercise_progress(
    topic_id: str,
    lesson_id: UUID,
):
    lesson_id = str(lesson_id)

    require_lesson(
        topic_id,
        lesson_id,
    )

    return exercise_service.get_progress(
        topic_id,
        lesson_id,
    )


@router.get(
    "/topics/{topic_id}/{lesson_id}/attempts"
)
def list_exercise_attempts(
    topic_id: str,
    lesson_id: UUID,
):
    lesson_id = str(lesson_id)

    require_lesson(
        topic_id,
        lesson_id,
    )

    attempts = exercise_service.get_attempts(
        topic_id,
        lesson_id,
    )

    return [
        attempt.model_dump(mode="json")
        for attempt in attempts
    ]


@router.post(
    "/topics/{topic_id}/{lesson_id}/attempts",
    status_code=201,
)
def submit_exercise_answer(
    topic_id: str,
    lesson_id: UUID,
    payload: ExerciseAnswerRequest,
):
    lesson_id = str(lesson_id)

    lesson = require_lesson(
        topic_id,
        lesson_id,
    )

    if not (
        0 <= payload.exercise_index
        < len(lesson.content.exercises)
    ):
        raise HTTPException(
            status_code=422,
            detail="Invalid exercise index",
        )

    exercise = lesson.content.exercises[
        payload.exercise_index
    ]

    try:
        exercise_service.evaluate(
            exercise,
            payload.answer,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    attempt = exercise_service.submit_answer(
        topic_id,
        lesson_id,
        payload.exercise_index,
        payload.answer,
    )

    return attempt.model_dump(
        mode="json"
    )


@router.get(
    "/topics/{topic_id}/{lesson_id}"
    "/attempts/{attempt_id}"
)
def get_exercise_attempt(
    topic_id: str,
    lesson_id: UUID,
    attempt_id: UUID,
):
    lesson_id = str(lesson_id)
    attempt_id = str(attempt_id)

    require_lesson(
        topic_id,
        lesson_id,
    )

    attempt = require_attempt(
        topic_id,
        lesson_id,
        attempt_id,
    )

    return attempt.model_dump(
        mode="json"
    )


@router.post(
    "/topics/{topic_id}/{lesson_id}"
    "/attempts/{attempt_id}/review"
)
def review_exercise_attempt(
    topic_id: str,
    lesson_id: UUID,
    attempt_id: UUID,
):
    lesson_id = str(lesson_id)
    attempt_id = str(attempt_id)

    require_lesson(
        topic_id,
        lesson_id,
    )

    require_attempt(
        topic_id,
        lesson_id,
        attempt_id,
    )

    try:
        attempt = exercise_service.review_attempt(
            topic_id,
            lesson_id,
            attempt_id,
        )

    except Exception as error:
        raise_ai_error(error)

    return attempt.model_dump(
        mode="json"
    )