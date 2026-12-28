import json
import re
import unicodedata

from datetime import datetime, timezone

from google import genai
from google.genai import types

from ..config import settings
from ..models.spoken_exercise import (
    SpokenExerciseType,
)
from ..models.spoken_review import (
    SpokenReviewRecord,
    SpokenReviewResult,
    SpokenReviewStatus,
)
from ..prompts.spoken_review import (
    SPOKEN_REVIEW_PROMPT,
    SPOKEN_REVIEW_PROMPT_VERSION,
)
from .conversation_analyzer import (
    AnalysisValidationError,
)
from .spoken_audio import (
    SpokenAudioError,
    spoken_audio,
)
from .spoken_exercise_storage import (
    spoken_exercise_storage,
)


class SpokenReviewer:
    MIN_CONFIDENCE = 0.75

    SCORE_FIELDS = (
        "pronunciation_score",
        "rhythm_score",
        "fluency_score",
        "grammar_score",
        "vocabulary_score",
    )

    def __init__(
        self,
        model=None,
        storage=None,
        client=None,
    ):
        self.model = (
            model
            or settings.gemini_analysis_model
        )

        self.storage = (
            storage
            if storage is not None
            else spoken_exercise_storage
        )

        self.client = (
            client
            if client is not None
            else genai.Client(
                api_key=settings.gemini_api_key,
                http_options=types.HttpOptions(
                    retry_options=(
                        types.HttpRetryOptions(
                            attempts=1,
                        )
                    ),
                ),
            )
        )

    def get_config(self):
        return types.GenerateContentConfig(
            system_instruction=(
                SPOKEN_REVIEW_PROMPT
            ),
            response_mime_type="application/json",
            response_json_schema=(
                SpokenReviewResult.model_json_schema()
            ),
            temperature=0.1,
        )

    def prepare_input(
        self,
        attempt,
    ):
        return {
            "task": attempt.task.model_dump(
                mode="json",
                exclude_none=True,
            ),
            "recording": {
                "duration_seconds": (
                    attempt.recording.duration_seconds
                ),
                "detected_speech_seconds": (
                    attempt.recording.detected_speech_seconds
                ),
            },
        }

    def prepare_contents(
        self,
        attempt,
    ):
        audio_path = self.storage.get_audio_path(
            attempt.attempt_id
        )

        size_limit = spoken_audio.get_size_limit(
            attempt.task.exercise_type.value
        )

        with audio_path.open("rb") as file:
            audio_data = file.read(
                size_limit + 1
            )

        if len(audio_data) > size_limit:
            raise SpokenAudioError(
                "Audio file is too large"
            )

        if (
            len(audio_data)
            != attempt.recording.file_size_bytes
        ):
            raise SpokenAudioError(
                "Stored recording size mismatch"
            )

        input_data = self.prepare_input(
            attempt
        )

        return [
            types.Part.from_text(
                text=json.dumps(
                    input_data,
                    ensure_ascii=False,
                )
            ),
            types.Part.from_bytes(
                data=audio_data,
                mime_type="audio/wav",
            ),
        ]

    def normalize_text(
        self,
        text,
    ):
        return unicodedata.normalize(
            "NFC",
            text,
        ).replace(
            "\u2019",
            "'",
        ).casefold()

    def contains_expression(
        self,
        expression,
        text,
    ):
        expression = self.normalize_text(
            expression.strip()
        )

        text = self.normalize_text(
            text or ""
        )

        if not expression:
            return False

        return bool(
            re.search(
                rf"(?<!\w){re.escape(expression)}(?!\w)",
                text,
            )
        )

    def validate_findings(
        self,
        result,
        task,
    ):
        if task.exercise_type in (
            SpokenExerciseType.PRONUNCIATION,
            SpokenExerciseType.SHADOWING,
        ):
            evidence_text = (
                task.reference_text_it
            )

        else:
            evidence_text = (
                result.transcription_it
            )

        findings = []

        seen = set()

        for finding in result.pronunciation_findings:
            if (
                finding.confidence
                < self.MIN_CONFIDENCE
            ):
                continue

            if not self.contains_expression(
                finding.word_it,
                evidence_text,
            ):
                continue

            key = self.normalize_text(
                finding.word_it.strip()
            )

            if key in seen:
                continue

            seen.add(key)

            findings.append(finding)

        return findings

    def insufficient_evidence(
        self,
        result,
    ):
        return result.model_copy(
            update={
                **{
                    field: None
                    for field in self.SCORE_FIELDS
                },
                "status": (
                    SpokenReviewStatus.INSUFFICIENT_EVIDENCE
                ),
                "task_fulfilled": None,
                "pronunciation_findings": [],
                "strengths_tr": [],
                "improvement_points_tr": [],
                "corrected_answer_it": None,
                "natural_alternative_it": None,
                "feedback_tr": (
                    "Bu ses kaydı güvenilir bir "
                    "değerlendirme için yeterli değil. "
                    "Lütfen yeniden kayıt yap."
                ),
            }
        )

    def validate_result(
        self,
        result,
        task,
    ):
        if (
            result.status
            == SpokenReviewStatus.INSUFFICIENT_EVIDENCE
            or result.confidence
            < self.MIN_CONFIDENCE
        ):
            return self.insufficient_evidence(
                result
            )

        updates = {
            "pronunciation_findings": (
                self.validate_findings(
                    result,
                    task,
                )
            ),
        }

        if task.exercise_type in (
            SpokenExerciseType.PRONUNCIATION,
            SpokenExerciseType.SHADOWING,
        ):
            updates.update(
                {
                    "grammar_score": None,
                    "vocabulary_score": None,
                    "corrected_answer_it": None,
                    "natural_alternative_it": None,
                }
            )

        if (
            task.exercise_type
            == SpokenExerciseType.PRONUNCIATION
        ):
            updates["fluency_score"] = None

        result = result.model_copy(
            update=updates
        )

        has_assessment = any(
            getattr(
                result,
                field,
            ) is not None
            for field in self.SCORE_FIELDS
        )

        if (
            not has_assessment
            and result.task_fulfilled is None
            and not result.pronunciation_findings
        ):
            return self.insufficient_evidence(
                result
            )

        return result

    def analyze(
        self,
        attempt_id,
    ):
        attempt = self.storage.get_attempt(
            attempt_id
        )

        contents = self.prepare_contents(
            attempt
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
                "Empty spoken review response"
            )

        result = (
            SpokenReviewResult.model_validate_json(
                response.text
            )
        )

        result = self.validate_result(
            result,
            attempt.task,
        )

        usage = {}

        if response.usage_metadata:
            usage = (
                response.usage_metadata.model_dump(
                    mode="json",
                    exclude_none=True,
                )
            )

        return SpokenReviewRecord(
            attempt_id=attempt_id,
            model=self.model,
            prompt_version=(
                SPOKEN_REVIEW_PROMPT_VERSION
            ),
            created_at=datetime.now(
                timezone.utc
            ).isoformat(),
            result=result,
            usage=usage,
        )

    def close(self):
        self.client.close()