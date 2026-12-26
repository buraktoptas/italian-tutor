from enum import Enum

from pydantic import BaseModel, Field

from .analysis import CEFRLevel


class SkillType(str, Enum):
    OVERALL = "overall"
    GRAMMAR = "grammar"
    VOCABULARY = "vocabulary"
    NATURALNESS = "naturalness"
    PRONUNCIATION = "pronunciation"
    FLUENCY = "fluency"
    COMPREHENSION = "comprehension"


class EstimateStatus(str, Enum):
    UNAVAILABLE = "unavailable"
    PROVISIONAL = "provisional"
    INCONSISTENT = "inconsistent"
    CONSISTENT = "consistent"


class SkillObservation(BaseModel):
    session_id: str

    analysis_version: int = Field(ge=1)

    started_at: str

    duration_seconds: float = Field(ge=0)

    skill: SkillType

    estimated_level: CEFRLevel

    score: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    confidence: float = Field(
        ge=0,
        le=1,
    )

    audio_analyzed: bool = False

    model: str


class SkillLevelEstimate(BaseModel):
    skill: SkillType

    status: EstimateStatus

    estimated_level: CEFRLevel | None = None

    provisional_level: CEFRLevel | None = None

    median_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    median_model_confidence: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )

    agreement: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )

    total_observations: int = Field(
        default=0,
        ge=0,
    )

    evaluated_seconds: float = Field(
        default=0,
        ge=0,
    )

    observations: list[SkillObservation] = Field(
        default_factory=list,
    )

    explanation_tr: str


class CEFRProgressReport(BaseModel):
    version: str = "1.0"

    generated_at: str

    overall: SkillLevelEstimate

    skills: list[SkillLevelEstimate] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    def get_skill(self, skill):
        if skill == SkillType.OVERALL:
            return self.overall

        return next(
            (
                item
                for item in self.skills
                if item.skill == skill
            ),
            None,
        )