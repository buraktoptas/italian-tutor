from datetime import datetime, timezone

from google.genai import types

from ..models.spoken_exercise import (
    SpokenExerciseType,
)
from ..models.spoken_batch_review import (
    SpokenBatchReviewRecord,
    SpokenBatchReviewResult,
)
from ..prompts.spoken_review import (
    SPOKEN_REVIEW_PROMPT,
    SPOKEN_REVIEW_PROMPT_VERSION,
)
from .conversation_analyzer import (
    AnalysisValidationError,
)
from .spoken_reviewer import SpokenReviewer


BATCH_PROMPT_VERSION = (
    f"{SPOKEN_REVIEW_PROMPT_VERSION}+batch-1.1"
)


BATCH_INSTRUCTIONS = """
BATCH PRONUNCIATION ASSESSMENT

The request contains multiple independent
pronunciation exercises.

Each exercise is presented as:

1. JSON context containing its unique attempt_id.
2. The corresponding student audio recording.

Evaluate each audio recording independently.

Return exactly one result per supplied attempt_id.

Preserve attempt IDs exactly.

Do not omit exercises.

Do not duplicate exercises.

Do not combine recordings or transfer
pronunciation findings between exercises.

Do not assume that difficulty with one word
implies difficulty with another word.

Apply the same confidence and evidence rules
to every exercise independently.

If one recording contains insufficient evidence,
return insufficient_evidence for that item only.

Do not reject the entire batch merely because
one recording cannot be assessed.

Do not assess grammar, vocabulary or general
fluency in these pronunciation exercises.

Return the batch JSON structure defined
by the response schema.
""".strip()

BATCH_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "topic_id": {
            "type": "string",
        },
        "target_sound": {
            "type": "string",
        },
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "attempt_id": {
                        "type": "string",
                    },
                    "result": {
                        "type": "object",
                        "properties": {
                            "status": {
                                "type": "string",
                                "enum": [
                                    "assessed",
                                    "insufficient_evidence",
                                ],
                            },
                            "confidence": {
                                "type": "number",
                            },
                            "transcription_it": {
                                "type": "string",
                            },
                            "pronunciation_score": {
                                "type": "number",
                            },
                            "rhythm_score": {
                                "type": "number",
                            },
                            "task_fulfilled": {
                                "type": "boolean",
                            },
                            "pronunciation_findings": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "word_it": {
                                            "type": "string",
                                        },
                                        "issue_tr": {
                                            "type": "string",
                                        },
                                        "practice_it": {
                                            "type": "string",
                                        },
                                        "confidence": {
                                            "type": "number",
                                        },
                                    },
                                    "required": [
                                        "word_it",
                                        "issue_tr",
                                        "practice_it",
                                        "confidence",
                                    ],
                                },
                            },
                            "strengths_tr": {
                                "type": "array",
                                "items": {
                                    "type": "string",
                                },
                            },
                            "improvement_points_tr": {
                                "type": "array",
                                "items": {
                                    "type": "string",
                                },
                            },
                            "feedback_tr": {
                                "type": "string",
                            },
                            "limitations_tr": {
                                "type": "array",
                                "items": {
                                    "type": "string",
                                },
                            },
                        },
                        "required": [
                            "status",
                            "confidence",
                            "feedback_tr",
                        ],
                    },
                },
                "required": [
                    "attempt_id",
                    "result",
                ],
            },
        },
    },
    "required": ["items"],
}

class SpokenBatchReviewer(SpokenReviewer):
    MIN_BATCH_SIZE = 2

    MAX_BATCH_SIZE = 5

    def __init__(
        self,
        attempt_ids,
        model=None,
        storage=None,
        client=None,
    ):
        self.attempt_ids = list(
            attempt_ids
        )

        if not (
            self.MIN_BATCH_SIZE
            <= len(self.attempt_ids)
            <= self.MAX_BATCH_SIZE
        ):
            raise ValueError(
                "Invalid spoken batch size"
            )

        if (
            len(self.attempt_ids)
            != len(set(self.attempt_ids))
        ):
            raise ValueError(
                "Duplicate spoken attempt IDs"
            )

        super().__init__(
            model=model,
            storage=storage,
            client=client,
        )

    def get_config(self):
        return types.GenerateContentConfig(
            system_instruction=(
                f"{SPOKEN_REVIEW_PROMPT}\n\n"
                f"{BATCH_INSTRUCTIONS}\n\n"
                "Use only the fields defined "
                "in the batch response schema. "
                "Omit unavailable optional fields "
                "instead of returning null. "
                "Confidence must be between 0 and 1. "
                "Scores must be between 0 and 100. "
                "Return at most 10 pronunciation "
                "findings and at most 5 strengths "
                "and improvement points per item."
            ),
            response_mime_type="application/json",
            response_json_schema=(
                BATCH_RESPONSE_SCHEMA
            ),
            temperature=0.1,
        )

    def prepare_input(
        self,
        attempt,
    ):
        return {
            "attempt_id": attempt.attempt_id,
            **super().prepare_input(
                attempt
            ),
        }

    def get_attempts(self):
        attempts = []

        for attempt_id in self.attempt_ids:
            attempt = self.storage.get_attempt(
                attempt_id
            )

            if attempt.attempt_id != attempt_id:
                raise ValueError(
                    "Spoken attempt mismatch"
                )

            if (
                attempt.task.exercise_type
                != SpokenExerciseType.PRONUNCIATION
            ):
                raise ValueError(
                    "Batch review requires "
                    "pronunciation exercises"
                )

            attempts.append(attempt)

        return attempts

    def prepare_batch_contents(
        self,
        attempts,
    ):
        contents = []

        for attempt in attempts:
            contents.extend(
                self.prepare_contents(
                    attempt
                )
            )

        return contents

    def validate_batch_result(
        self,
        result,
        attempts,
    ):
        attempts_by_id = {
            attempt.attempt_id: attempt
            for attempt in attempts
        }

        items_by_id = {}

        for item in result.items:
            if (
                item.attempt_id
                not in attempts_by_id
            ):
                raise AnalysisValidationError(
                    "Unknown batch attempt ID"
                )

            if (
                item.attempt_id
                in items_by_id
            ):
                raise AnalysisValidationError(
                    "Duplicate batch result"
                )

            attempt = attempts_by_id[
                item.attempt_id
            ]

            validated = self.validate_result(
                item.result,
                attempt.task,
            )

            items_by_id[
                item.attempt_id
            ] = item.model_copy(
                update={
                    "result": validated,
                }
            )

        if (
            set(items_by_id)
            != set(attempts_by_id)
        ):
            raise AnalysisValidationError(
                "Missing batch results"
            )

        return SpokenBatchReviewResult(
            items=[
                items_by_id[
                    attempt.attempt_id
                ]
                for attempt in attempts
            ]
        )

    def analyze(
        self,
        batch_id,
    ):
        attempts = self.get_attempts()

        contents = (
            self.prepare_batch_contents(
                attempts
            )
        )

        response = (
            self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=self.get_config(),
            )
        )

        if not response.text:
            raise AnalysisValidationError(
                "Empty spoken batch response"
            )

        result = (
            SpokenBatchReviewResult.model_validate_json(
                response.text
            )
        )

        result = self.validate_batch_result(
            result,
            attempts,
        )

        usage = {}

        if response.usage_metadata:
            usage = (
                response.usage_metadata.model_dump(
                    mode="json",
                    exclude_none=True,
                )
            )

        return SpokenBatchReviewRecord(
            batch_id=batch_id,
            model=self.model,
            prompt_version=BATCH_PROMPT_VERSION,
            created_at=datetime.now(
                timezone.utc
            ).isoformat(),
            result=result,
            usage=usage,
        )