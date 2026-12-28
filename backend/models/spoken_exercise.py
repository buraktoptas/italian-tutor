from enum import Enum

from pydantic import (
    BaseModel,
    Field,
    model_validator,
)


class SpokenExerciseType(str, Enum):
    PRONUNCIATION = "pronunciation"
    SHADOWING = "shadowing"
    ORAL_RESPONSE = "oral_response"


class SpokenExerciseTask(BaseModel):
    exercise_type: SpokenExerciseType

    prompt_it: str = Field(
        min_length=1,
        max_length=1000,
    )

    instruction_tr: str = Field(
        min_length=1,
        max_length=1000,
    )

    reference_text_it: str | None = Field(
        default=None,
        max_length=1000,
    )

    topic_id: str | None = None

    @model_validator(mode="after")
    def validate_task(self):
        if (
            not self.prompt_it.strip()
            or not self.instruction_tr.strip()
        ):
            raise ValueError(
                "Exercise instructions cannot be empty"
            )

        if self.exercise_type in (
            SpokenExerciseType.PRONUNCIATION,
            SpokenExerciseType.SHADOWING,
        ):
            if (
                self.reference_text_it is None
                or not self.reference_text_it.strip()
            ):
                raise ValueError(
                    "Reference text is required"
                )

        elif self.reference_text_it is not None:
            raise ValueError(
                "Oral responses do not require "
                "fixed reference text"
            )

        return self


class SpokenRecording(BaseModel):
    duration_seconds: float = Field(
        gt=0,
        allow_inf_nan=False,
    )

    detected_speech_seconds: float = Field(
        gt=0,
        allow_inf_nan=False,
    )

    file_size_bytes: int = Field(gt=0)

    segment_count: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_duration(self):
        if (
            self.detected_speech_seconds
            > self.duration_seconds + 1e-9
        ):
            raise ValueError(
                "Speech duration exceeds recording duration"
            )

        return self

    @property
    def speech_ratio(self):
        return min(
            1.0,
            self.detected_speech_seconds
            / self.duration_seconds,
        )


class SpokenExerciseAttempt(BaseModel):
    attempt_id: str = Field(min_length=1)

    schema_version: str = "1.0"

    created_at: str

    task: SpokenExerciseTask

    recording: SpokenRecording