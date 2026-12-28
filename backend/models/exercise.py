from enum import Enum

from pydantic import BaseModel, Field

from .lesson import ExerciseType
from .analysis import CEFRLevel

class ExerciseResultStatus(str, Enum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    NEEDS_REVIEW = "needs_review"
    
class ExerciseReviewResult(BaseModel):
    status: ExerciseResultStatus

    confidence: float = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
    )

    grammar_correct: bool | None = None

    meaning_preserved: bool | None = None

    target_requirement_met: bool | None = None

    corrected_answer: str | None = None

    natural_alternative: str | None = None

    feedback_tr: str = Field(min_length=1)


class ExerciseReviewRecord(BaseModel):
    attempt_id: str

    model: str

    created_at: str

    prompt_version: str

    result: ExerciseReviewResult

    usage: dict = Field(
        default_factory=dict,
    )


class ExerciseAttempt(BaseModel):
    attempt_id: str

    topic_id: str

    lesson_id: str

    exercise_index: int = Field(ge=0)

    exercise_type: ExerciseType

    submitted_at: str

    answer: str = Field(min_length=1)

    status: ExerciseResultStatus

    expected_answers: list[str] = Field(
        min_length=1,
    )

    explanation_tr: str

    evaluation_method: str = "local"
    
    review: ExerciseReviewRecord | None = None

    @property
    def is_correct(self):
        if self.status == ExerciseResultStatus.NEEDS_REVIEW:
            return None

        return (
            self.status
            == ExerciseResultStatus.CORRECT
        )