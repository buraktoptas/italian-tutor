from enum import Enum

from pydantic import BaseModel, Field


class SpokenReviewStatus(str, Enum):
    ASSESSED = "assessed"

    INSUFFICIENT_EVIDENCE = (
        "insufficient_evidence"
    )


class PronunciationFinding(BaseModel):
    word_it: str = Field(
        min_length=1,
        max_length=100,
    )

    topic_id: str | None = None

    target_sound: str | None = Field(
        default=None,
        max_length=30,
    )

    issue_tr: str = Field(
        min_length=1,
    )

    practice_it: str = Field(
        min_length=1,
        max_length=250,
    )

    confidence: float = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
    )


class SpokenReviewResult(BaseModel):
    status: SpokenReviewStatus

    confidence: float = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
    )

    transcription_it: str | None = None

    pronunciation_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    rhythm_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    fluency_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    grammar_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    vocabulary_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
        allow_inf_nan=False,
    )

    task_fulfilled: bool | None = None

    pronunciation_findings: list[
        PronunciationFinding
    ] = Field(
        default_factory=list,
        max_length=10,
    )

    strengths_tr: list[str] = Field(
        default_factory=list,
        max_length=5,
    )

    improvement_points_tr: list[str] = Field(
        default_factory=list,
        max_length=5,
    )

    corrected_answer_it: str | None = None

    natural_alternative_it: str | None = None

    feedback_tr: str = Field(
        min_length=1,
    )

    limitations_tr: list[str] = Field(
        default_factory=list,
    )


class SpokenReviewRecord(BaseModel):
    attempt_id: str

    schema_version: str = "1.0"

    prompt_version: str

    created_at: str

    model: str

    batch_id: str | None = None

    result: SpokenReviewResult

    usage: dict = Field(
        default_factory=dict,
    )