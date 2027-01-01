from typing import Literal

from pydantic import BaseModel

from .spoken_exercise import (
    SpokenExerciseTask,
)


class SpeakingSuggestion(BaseModel):
    task: SpokenExerciseTask

    source: Literal[
        "conversation_error",
        "lesson",
        "vocabulary",
    ]

    reason_tr: str