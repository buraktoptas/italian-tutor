from enum import Enum

from pydantic import BaseModel, Field


class MasteryStatus(str, Enum):
    NOT_OBSERVED = "not_observed"
    UNCONFIRMED = "unconfirmed"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    NEEDS_PRACTICE = "needs_practice"
    DEVELOPING = "developing"
    STRONG = "strong"


class TopicMastery(BaseModel):
    topic_id: str

    topic_name: str

    status: MasteryStatus

    lifetime_accuracy: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    recent_accuracy: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    confirmed_uses: int = Field(ge=0)

    recent_confirmed_uses: int = Field(ge=0)

    confirmed_sessions: int = Field(ge=0)

    recurring_errors: bool = False

    assessment_mismatch: bool = False

    sufficient_evidence: bool = False

    self_corrections: int = Field(default=0, ge=0)

    assisted_corrections: int = Field(default=0, ge=0)

    self_correction_rate: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    explanation_tr: str