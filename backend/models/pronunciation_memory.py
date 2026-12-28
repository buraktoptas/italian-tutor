from enum import Enum

from pydantic import BaseModel, Field


class PronunciationSource(str, Enum):
    CONVERSATION = "conversation"

    EXERCISE = "exercise"


class PronunciationObservation(BaseModel):
    source: PronunciationSource

    source_id: str

    observation_group_id: str

    observed_at: str

    topic_id: str | None = None

    target_sound: str | None = None

    word_it: str

    issue_tr: str

    confidence: float = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
    )


class PronunciationPracticeAttempt(BaseModel):
    attempt_id: str

    observed_at: str

    reference_text_it: str

    status: str

    batch_id: str | None = None

    score: float | None = Field(
        default=None,
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    confidence: float | None = Field(
        default=None,
        ge=0,
        le=1,
        allow_inf_nan=False,
    )


class PronunciationMemory(BaseModel):
    version: str = "1.0"

    generated_at: str

    observations: list[
        PronunciationObservation
    ] = Field(
        default_factory=list,
    )

    practice_attempts: list[
        PronunciationPracticeAttempt
    ] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )