from enum import Enum

from pydantic import BaseModel, Field


class TrendDirection(str, Enum):
    NOT_OBSERVED = "not_observed"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    IMPROVING = "improving"
    STABLE = "stable"
    DECLINING = "declining"


class SessionTopicObservation(BaseModel):
    session_id: str

    started_at: str

    correct_uses: int = Field(ge=0)

    incorrect_uses: int = Field(ge=0)

    @property
    def confirmed_uses(self):
        return (
            self.correct_uses
            + self.incorrect_uses
        )

    @property
    def accuracy(self):
        if self.confirmed_uses == 0:
            return None

        return round(
            self.correct_uses
            / self.confirmed_uses
            * 100,
            2,
        )


class TrendPeriod(BaseModel):
    session_ids: list[str] = Field(
        default_factory=list,
    )

    correct_uses: int = Field(default=0, ge=0)

    incorrect_uses: int = Field(default=0, ge=0)

    started_at: str | None = None

    ended_at: str | None = None

    @property
    def sessions(self):
        return len(self.session_ids)

    @property
    def confirmed_uses(self):
        return (
            self.correct_uses
            + self.incorrect_uses
        )

    @property
    def accuracy(self):
        if self.confirmed_uses == 0:
            return None

        return round(
            self.correct_uses
            / self.confirmed_uses
            * 100,
            2,
        )


class TopicTrend(BaseModel):
    topic_id: str

    topic_name: str

    direction: TrendDirection

    observations: list[SessionTopicObservation] = Field(
        default_factory=list,
    )

    previous_period: TrendPeriod = Field(
        default_factory=TrendPeriod,
    )

    recent_period: TrendPeriod = Field(
        default_factory=TrendPeriod,
    )

    accuracy_change: float | None = Field(
        default=None,
        ge=-100,
        le=100,
    )

    sufficient_evidence: bool = False

    assessment_mismatch: bool = False

    explanation_tr: str


class LearningTrendReport(BaseModel):
    version: str = "1.0"

    generated_at: str

    topics: list[TopicTrend] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    def get_topic(self, topic_id):
        return next(
            (
                topic
                for topic in self.topics
                if topic.topic_id == topic_id
            ),
            None,
        )