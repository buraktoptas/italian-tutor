from enum import Enum

from pydantic import BaseModel, Field


class TargetStatus(str, Enum):
    NOT_ANALYZED = "not_analyzed"
    NOT_OBSERVED = "not_observed"
    UNCONFIRMED = "unconfirmed"
    CORRECT_ONLY = "correct_only"
    INCORRECT_ONLY = "incorrect_only"
    MIXED = "mixed"


class TargetResult(BaseModel):
    topic_id: str

    topic_name: str

    status: TargetStatus

    correct_uses: int = Field(default=0, ge=0)

    incorrect_uses: int = Field(default=0, ge=0)

    uncertain_uses: int = Field(default=0, ge=0)

    suggestions: int = Field(default=0, ge=0)

    unverified_uses: int = Field(default=0, ge=0)

    self_corrections: int = Field(default=0, ge=0)

    assisted_corrections: int = Field(default=0, ge=0)

    @property
    def confirmed_uses(self):
        return (
            self.correct_uses
            + self.incorrect_uses
        )

    @property
    def total_observations(self):
        return (
            self.confirmed_uses
            + self.uncertain_uses
            + self.suggestions
            + self.unverified_uses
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


class SessionTargetReport(BaseModel):
    session_id: str

    started_at: str

    analysis_status: str

    analysis_version: int | None = None

    learning_data_available: bool = False

    targets: list[TargetResult] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    @property
    def target_count(self):
        return len(self.targets)

    @property
    def observed_target_count(self):
        return sum(
            target.total_observations > 0
            for target in self.targets
        )

    @property
    def confirmed_target_count(self):
        return sum(
            target.confirmed_uses > 0
            for target in self.targets
        )

    @property
    def observation_coverage(self):
        if (
            not self.learning_data_available
            or self.target_count == 0
        ):
            return None

        return round(
            self.observed_target_count
            / self.target_count
            * 100,
            2,
        )


class TargetHistory(BaseModel):
    version: str = "1.0"

    generated_at: str

    sessions: list[SessionTargetReport] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    def get_topic_history(self, topic_id):
        return [
            (session, target)
            for session in self.sessions
            for target in session.targets
            if target.topic_id == topic_id
        ]