from pydantic import BaseModel, Field

from .learning_attempt import LearningTopicStatistics


class ProfileSession(BaseModel):
    session_id: str

    analysis_version: int = Field(ge=1)

    started_at: str

    duration_seconds: float = Field(
        default=0,
        ge=0,
    )

    analysis_schema_version: str

    learning_data_version: str

    audio_analyzed: bool = False


class TopicProgress(BaseModel):
    topic_id: str

    topic_name: str

    lifetime: LearningTopicStatistics

    recent: LearningTopicStatistics

    observed_sessions: int = Field(
        default=0,
        ge=0,
    )

    confirmed_sessions: int = Field(
        default=0,
        ge=0,
    )

    error_sessions: int = Field(
        default=0,
        ge=0,
    )

    recent_observed_sessions: int = Field(
        default=0,
        ge=0,
    )

    assessment_mismatch_sessions: int = Field(
        default=0,
        ge=0,
    )

    first_observed_at: str | None = None

    last_observed_at: str | None = None

    last_error_at: str | None = None

    @property
    def has_observations(self):
        return self.observed_sessions > 0

    @property
    def has_recurring_errors(self):
        return self.error_sessions >= 2

    @property
    def has_assessment_mismatches(self):
        return self.assessment_mismatch_sessions > 0

    @property
    def accuracy_change(self):
        lifetime_accuracy = self.lifetime.accuracy
        recent_accuracy = self.recent.accuracy

        if (
            lifetime_accuracy is None
            or recent_accuracy is None
        ):
            return None

        return round(
            recent_accuracy - lifetime_accuracy,
            2,
        )


class LearnerProfile(BaseModel):
    version: str = "1.0"

    generated_at: str

    topic_catalog_version: str

    recent_window_sessions: int = Field(
        default=5,
        ge=1,
    )

    conversation_seconds: float = Field(
        default=0,
        ge=0,
    )

    sessions: list[ProfileSession] = Field(
        default_factory=list,
    )

    topics: list[TopicProgress] = Field(
        default_factory=list,
    )

    skipped_session_ids: list[str] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    @property
    def analyzed_sessions(self):
        return len(self.sessions)

    @property
    def observed_topic_count(self):
        return sum(
            topic.has_observations
            for topic in self.topics
        )

    @property
    def recurring_error_topic_count(self):
        return sum(
            topic.has_recurring_errors
            for topic in self.topics
        )

    @property
    def total_correct_uses(self):
        return sum(
            topic.lifetime.correct_uses
            for topic in self.topics
        )

    @property
    def total_incorrect_uses(self):
        return sum(
            topic.lifetime.incorrect_uses
            for topic in self.topics
        )

    @property
    def total_self_corrections(self):
        return sum(
            topic.lifetime.self_corrections
            for topic in self.topics
        )

    @property
    def total_assisted_corrections(self):
        return sum(
            topic.lifetime.assisted_corrections
            for topic in self.topics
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