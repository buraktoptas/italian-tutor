from enum import Enum

from pydantic import BaseModel, Field, model_validator

class CorrectionKind(str, Enum):
    SELF = "self"
    TUTOR_ASSISTED = "tutor_assisted"

class AttemptOutcome(str, Enum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    UNCERTAIN = "uncertain"
    SUGGESTION = "suggestion"
    UNVERIFIED = "unverified"


class ObservationSource(str, Enum):
    MISTAKE = "mistake"
    CORRECT_USAGE = "correct_usage"


class LearningAttempt(BaseModel):
    attempt_id: str = Field(min_length=1)

    topic_id: str = Field(min_length=1)

    topic_name: str = Field(min_length=1)

    message_id: str | None = None

    expression: str = Field(min_length=1)

    transcript_start: int | None = Field(
        default=None,
        ge=0,
    )

    transcript_end: int | None = Field(
        default=None,
        ge=0,
    )

    outcome: AttemptOutcome

    confidence: float = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
    )

    source: ObservationSource

    source_index: int = Field(ge=0)

    reason: str | None = None

    @model_validator(mode="after")
    def validate_transcript_range(self):
        start = self.transcript_start
        end = self.transcript_end

        if (start is None) != (end is None):
            raise ValueError(
                "Both transcript positions must be provided"
            )

        if start is not None:
            if self.message_id is None:
                raise ValueError(
                    "Transcript positions require a message ID"
                )

            if end <= start:
                raise ValueError(
                    "Transcript end must be greater than start"
                )

        return self

    @property
    def counts_towards_accuracy(self):
        return self.outcome in (
            AttemptOutcome.CORRECT,
            AttemptOutcome.INCORRECT,
        )

class VerifiedCorrection(BaseModel):
    mistake_attempt_id: str = Field(min_length=1)

    topic_id: str = Field(min_length=1)

    kind: CorrectionKind

    expression: str = Field(min_length=1)

    message_id: str = Field(min_length=1)

    transcript_start: int = Field(ge=0)

    transcript_end: int = Field(ge=0)

    tutor_message_id: str | None = None

    confidence: float = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def validate_correction(self):
        if self.transcript_end <= self.transcript_start:
            raise ValueError(
                "Invalid correction transcript range"
            )

        if self.kind == CorrectionKind.SELF:
            if self.tutor_message_id is not None:
                raise ValueError(
                    "Self-correction cannot require a tutor"
                )

        elif self.tutor_message_id is None:
            raise ValueError(
                "Assisted correction requires tutor evidence"
            )

        return self

class LearningTopicStatistics(BaseModel):
    topic_id: str

    topic_name: str

    correct_uses: int = Field(default=0, ge=0)

    incorrect_uses: int = Field(default=0, ge=0)

    uncertain_uses: int = Field(default=0, ge=0)

    suggestions: int = Field(default=0, ge=0)

    unverified_uses: int = Field(default=0, ge=0)
    
    self_corrections: int = Field(
        default=0,
        ge=0,
    )

    assisted_corrections: int = Field(
        default=0,
        ge=0,
    )

    @property
    def confirmed_uses(self):
        return (
            self.correct_uses
            + self.incorrect_uses
        )

    @property
    def opportunities(self):
        return (
            self.confirmed_uses
            + self.uncertain_uses
        )

    @property
    def total_observations(self):
        return (
            self.opportunities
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

    @property
    def total_corrections(self):
        return (
            self.self_corrections
            + self.assisted_corrections
        )

    @property
    def self_correction_rate(self):
        if self.incorrect_uses == 0:
            return None

        return round(
            self.self_corrections
            / self.incorrect_uses
            * 100,
            2,
        )

class LearningData(BaseModel):
    version: str = "1.0"

    attempts: list[LearningAttempt] = Field(
        default_factory=list,
    )
    
    corrections: list[VerifiedCorrection] = Field(
        default_factory=list,
    )

    topic_statistics: list[LearningTopicStatistics] = Field(
        default_factory=list,
    )

    eligible_priority_topic_ids: list[str] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    @model_validator(mode="after")
    def validate_unique_records(self):
        attempt_ids = [
            attempt.attempt_id
            for attempt in self.attempts
        ]

        if len(attempt_ids) != len(set(attempt_ids)):
            raise ValueError(
                "Duplicate learning attempt IDs"
            )

        topic_ids = [
            topic.topic_id
            for topic in self.topic_statistics
        ]

        if len(topic_ids) != len(set(topic_ids)):
            raise ValueError(
                "Duplicate learning topic statistics"
            )

        if len(self.eligible_priority_topic_ids) != len(
            set(self.eligible_priority_topic_ids)
        ):
            raise ValueError(
                "Duplicate eligible priority topics"
            )

        attempts_by_id = {
            attempt.attempt_id: attempt
            for attempt in self.attempts
        }

        correction_ids = set()
        correction_positions = set()

        for correction in self.corrections:
            attempt = attempts_by_id.get(
                correction.mistake_attempt_id
            )

            if (
                attempt is None
                or attempt.outcome
                != AttemptOutcome.INCORRECT
                or attempt.topic_id
                != correction.topic_id
            ):
                raise ValueError(
                    "Correction requires a matching mistake"
                )

            if correction.mistake_attempt_id in correction_ids:
                raise ValueError(
                    "Duplicate mistake correction"
                )

            position = (
                correction.topic_id,
                correction.message_id,
                correction.transcript_start,
                correction.transcript_end,
            )

            if position in correction_positions:
                raise ValueError(
                    "Duplicate correction position"
                )

            correction_ids.add(
                correction.mistake_attempt_id
            )

            correction_positions.add(position)
        
        return self