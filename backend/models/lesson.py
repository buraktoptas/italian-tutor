from enum import Enum

from pydantic import BaseModel, Field, model_validator

from .analysis import CEFRLevel
from .learning_priority import PracticeExample


class ExerciseType(str, Enum):
    MULTIPLE_CHOICE = "multiple_choice"
    FILL_IN_THE_BLANK = "fill_in_the_blank"
    SENTENCE_PRODUCTION = "sentence_production"


class LessonExample(BaseModel):
    italian: str = Field(min_length=1)

    translation_tr: str = Field(min_length=1)

    explanation_tr: str = Field(min_length=1)


class LessonMistake(BaseModel):
    incorrect: str = Field(min_length=1)

    corrected: str = Field(min_length=1)

    explanation_tr: str = Field(min_length=1)


class LessonExercise(BaseModel):
    exercise_type: ExerciseType

    instruction_tr: str = Field(min_length=1)

    question: str = Field(min_length=1)

    options: list[str] = Field(
        default_factory=list,
    )

    answers: list[str] = Field(
        min_length=1,
    )

    explanation_tr: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_exercise(self):
        if not all(
            answer.strip()
            for answer in self.answers
        ):
            raise ValueError(
                "Exercise answers cannot be empty"
            )

        if self.exercise_type == (
            ExerciseType.MULTIPLE_CHOICE
        ):
            if len(self.options) != 4:
                raise ValueError(
                    "Multiple choice requires four options"
                )

            normalized_options = {
                option.strip().casefold()
                for option in self.options
                if option.strip()
            }

            if len(normalized_options) != 4:
                raise ValueError(
                    "Options must be non-empty and unique"
                )

            if len(self.answers) != 1:
                raise ValueError(
                    "Multiple choice requires one answer"
                )

            if self.answers[0] not in self.options:
                raise ValueError(
                    "Answer must match an option"
                )

        elif self.options:
            raise ValueError(
                "Only multiple choice supports options"
            )

        return self


class LessonContext(BaseModel):
    topic_id: str = Field(min_length=1)

    topic_name: str = Field(min_length=1)

    learner_level: CEFRLevel | None = None

    conversation_level: CEFRLevel | None = None

    source_errors: list[PracticeExample] = Field(
        default_factory=list,
        max_length=5,
    )

    @property
    def personalized(self):
        return bool(self.source_errors)


class LessonContent(BaseModel):
    title_it: str = Field(min_length=1)

    title_tr: str = Field(min_length=1)

    introduction_tr: str = Field(min_length=1)

    explanation_tr: str = Field(min_length=1)

    rules_tr: list[str] = Field(
        min_length=1,
        max_length=10,
    )

    exceptions_tr: list[str] = Field(
        default_factory=list,
        max_length=8,
    )

    daily_usage_tr: str = Field(min_length=1)

    common_mistakes: list[LessonMistake] = Field(
        default_factory=list,
        max_length=8,
    )

    examples: list[LessonExample] = Field(
        min_length=3,
        max_length=10,
    )

    exercises: list[LessonExercise] = Field(
        min_length=3,
        max_length=10,
    )

    speaking_tasks_it: list[str] = Field(
        min_length=1,
        max_length=5,
    )

    summary_tr: str = Field(min_length=1)


class LessonRecord(BaseModel):
    lesson_id: str

    schema_version: str = "1.0"

    prompt_version: str

    created_at: str

    model: str

    context: LessonContext

    content: LessonContent

    usage: dict = Field(
        default_factory=dict,
    )