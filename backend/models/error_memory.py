from pydantic import BaseModel, Field

from .analysis import CorrectionKind, ErrorCategory, Severity


class ErrorOccurrence(BaseModel):
    attempt_id: str

    session_id: str

    analysis_version: int = Field(ge=1)

    observed_at: str

    message_id: str | None = None

    topic_id: str

    topic_name: str

    category: ErrorCategory

    severity: Severity

    original: str

    corrected: str

    natural_alternative: str | None = None

    explanation_tr: str

    evidence_quote: str

    confidence: float = Field(ge=0, le=1)

    transcript_start: int | None = None

    transcript_end: int | None = None

    audio_start_seconds: float | None = None

    audio_end_seconds: float | None = None

    correction_kind: CorrectionKind | None = None

    correction_expression: str | None = None


class TopicErrorHistory(BaseModel):
    topic_id: str

    topic_name: str

    occurrences: list[ErrorOccurrence] = Field(
        default_factory=list,
    )

    @property
    def total_errors(self):
        return len(self.occurrences)

    @property
    def error_sessions(self):
        return len({
            occurrence.session_id
            for occurrence in self.occurrences
        })

    @property
    def is_recurring(self):
        return self.error_sessions >= 2

    @property
    def first_observed_at(self):
        return min(
            (
                occurrence.observed_at
                for occurrence in self.occurrences
            ),
            default=None,
        )

    @property
    def last_observed_at(self):
        return max(
            (
                occurrence.observed_at
                for occurrence in self.occurrences
            ),
            default=None,
        )

    @property
    def self_corrections(self):
        return sum(
            occurrence.correction_kind
            == CorrectionKind.SELF
            for occurrence in self.occurrences
        )

    @property
    def assisted_corrections(self):
        return sum(
            occurrence.correction_kind
            == CorrectionKind.TUTOR_ASSISTED
            for occurrence in self.occurrences
        )


class ErrorMemory(BaseModel):
    version: str = "1.0"

    generated_at: str

    topics: list[TopicErrorHistory] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    @property
    def total_errors(self):
        return sum(
            topic.total_errors
            for topic in self.topics
        )

    @property
    def recurring_topic_count(self):
        return sum(
            topic.is_recurring
            for topic in self.topics
        )

    @property
    def observed_topic_count(self):
        return len(self.topics)

    def get_topic(self, topic_id):
        return next(
            (
                topic
                for topic in self.topics
                if topic.topic_id == topic_id
            ),
            None,
        )

    def get_recurring_topics(self):
        return [
            topic
            for topic in self.topics
            if topic.is_recurring
        ]
