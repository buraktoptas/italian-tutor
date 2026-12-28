import json

from datetime import datetime, timezone

from google import genai
from google.genai import types

from ..config import settings

from ..models.exercise import (
    ExerciseReviewRecord,
    ExerciseReviewResult,
)

from ..prompts.exercise_review import (
    EXERCISE_REVIEW_PROMPT,
    EXERCISE_REVIEW_PROMPT_VERSION,
)

from .conversation_analyzer import (
    AnalysisValidationError,
)

from .learning_topic_registry import (
    learning_topic_registry,
)


class ExerciseReviewer:
    def __init__(
        self,
        attempt,
        exercise,
        model=None,
    ):
        self.attempt = attempt

        self.exercise = exercise

        self.model = (
            model
            or settings.gemini_analysis_model
        )

        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(
                    attempts=1,
                ),
            ),
        )

    def prepare_input(self):
        topic = (
            learning_topic_registry.require_topic(
                self.attempt.topic_id
            )
        )

        return {
            "topic_id": topic.topic_id,
            "topic_name": topic.name_it,
            "exercise_type": (
                self.exercise.exercise_type.value
            ),
            "instruction_tr": (
                self.exercise.instruction_tr
            ),
            "question": self.exercise.question,
            "options": self.exercise.options,
            "sample_answers": self.exercise.answers,
            "student_answer": self.attempt.answer,
        }

    def get_config(self):
        return types.GenerateContentConfig(
            system_instruction=(
                EXERCISE_REVIEW_PROMPT
            ),
            response_mime_type="application/json",
            response_json_schema=(
                ExerciseReviewResult.model_json_schema()
            ),
            temperature=0.1,
        )

    def analyze(self, attempt_id):
        if attempt_id != self.attempt.attempt_id:
            raise ValueError(
                "Exercise attempt mismatch"
            )

        response = self.client.models.generate_content(
            model=self.model,
            contents=json.dumps(
                self.prepare_input(),
                ensure_ascii=False,
            ),
            config=self.get_config(),
        )

        if not response.text:
            raise AnalysisValidationError(
                "Empty exercise review response"
            )

        result = (
            ExerciseReviewResult.model_validate_json(
                response.text
            )
        )

        usage = {}

        if response.usage_metadata:
            usage = response.usage_metadata.model_dump(
                mode="json",
                exclude_none=True,
            )

        return ExerciseReviewRecord(
            attempt_id=attempt_id,
            model=self.model,
            created_at=datetime.now(
                timezone.utc
            ).isoformat(),
            prompt_version=(
                EXERCISE_REVIEW_PROMPT_VERSION
            ),
            result=result,
            usage=usage,
        )

    def close(self):
        self.client.close()