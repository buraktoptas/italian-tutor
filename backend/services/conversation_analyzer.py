import json
import logging
from datetime import datetime, timezone

from google import genai
from google.genai import types

from ..config import settings
from ..models.analysis import (
    AnalysisRecord,
    ConversationAnalysis,
    EvidenceSource,
    ErrorCategory,
)
from ..prompts.audio_analysis import (
    get_analysis_prompt,
    get_analysis_prompt_version,
)
from .audio_preparation import (
    AudioPreparation,
    AudioPreparationError,
)
from .audio_transfer import (
    AudioTransfer,
    AudioTransferError,
)
from .audio_validation import (
    audio_validator,
    AudioValidationError,
)
from .speech_activity import SpeechActivity
from .session_storage import session_storage

from .learning_topic_registry import (
    learning_topic_registry,
    LearningTopicRegistryError,
)
from .learning_data_validator import (
    learning_data_validator,
)

logger = logging.getLogger(__name__)


class AnalysisValidationError(ValueError):
    pass


class ConversationAnalyzer:
    def __init__(self, model=None):
        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(
                    attempts=1,
                ),
            ),
        )

        self.model = model or settings.gemini_analysis_model

        self.audio_preparation = AudioPreparation(
            storage=session_storage,
        )

        self.speech_activity = SpeechActivity(
            preparation=self.audio_preparation,
            storage=session_storage,
        )

        self.audio_transfer = AudioTransfer(
            client=self.client,
        )
        
    def get_learning_targets(self, metadata):
        guidance = metadata.get(
            "conversation_guidance"
        )

        if not isinstance(guidance, dict):
            return []

        topic_ids = guidance.get(
            "target_topic_ids", []
        )

        if not isinstance(topic_ids, list):
            return []

        targets = []
        seen = set()

        for topic_id in topic_ids:
            if not isinstance(topic_id, str):
                continue

            if topic_id in seen:
                continue

            topic = learning_topic_registry.get_topic(
                topic_id
            )

            if topic is None:
                continue

            targets.append({
                "topic_id": topic.topic_id,
                "topic_name": topic.name_it,
            })

            seen.add(topic_id)

            if len(targets) >= 3:
                break

        return targets

    def prepare_input(self, session_id):
        metadata = session_storage.get_metadata(
            session_id
        )

        messages = session_storage.get_transcript(
            session_id
        )

        if metadata["status"] == "in_progress":
            raise ValueError(
                "Cannot analyze an active conversation"
            )

        user_messages = [
            message
            for message in messages
            if message["speaker"] == "user"
            and message["text"].strip()
        ]

        if not user_messages:
            raise ValueError(
                "No student messages available"
            )

        input_data = {
            "session_id": session_id,
            "mode": metadata["mode"],
            "language": metadata["language"],
            "duration_seconds": metadata["duration_seconds"],
            "session_status": metadata["status"],
            "audio_available": False,
            "timestamp_type": "transcription_arrival",
            "messages": messages,
        }

        learning_targets = self.get_learning_targets(
            metadata
        )

        if learning_targets:
            input_data["learning_targets"] = (
                learning_targets
            )

        return input_data

    def prepare_audio(self, session_id, input_data):
        if not settings.analysis_audio_enabled:
            input_data["audio_unavailable_reason"] = (
                "audio_disabled"
            )
            return None

        try:
            audio_info = self.audio_preparation.prepare(
                session_id
            )

        except (AudioPreparationError, OSError):
            logger.warning(
                "Audio unavailable for session %s",
                session_id,
                exc_info=True,
            )

            input_data["audio_unavailable_reason"] = (
                "audio_unavailable"
            )

            return None

        input_data["audio_available"] = True
        input_data["audio_metadata"] = audio_info.to_dict()

        try:
            input_data["speech_activity"] = (
                self.speech_activity.analyze(session_id)
            )

        except Exception:
            logger.warning(
                "Speech activity analysis failed for session %s",
                session_id,
                exc_info=True,
            )

            input_data["speech_activity"] = {}

        return audio_info

    def get_config(
        self,
        audio_available=False,
        target_aware=False,
    ):
        prompt = get_analysis_prompt(
            audio_available=audio_available,
            target_aware=target_aware,
        )

        catalog_instruction = (
            learning_topic_registry.get_prompt_instruction(
                audio_available
            )
        )

        return types.GenerateContentConfig(
            system_instruction=(
                f"{prompt}\n\n{catalog_instruction}"
            ),
            response_mime_type="application/json",
            response_json_schema=(
                ConversationAnalysis.model_json_schema()
            ),
            temperature=0.2,
        )

    def validate_evidence(self, evidence, user_messages):
        if evidence.source != EvidenceSource.TRANSCRIPT:
            raise AnalysisValidationError(
                "Audio evidence is unavailable"
            )

        if (
            evidence.audio_start_seconds is not None
            or evidence.audio_end_seconds is not None
        ):
            raise AnalysisValidationError(
                "Audio timestamps are unavailable"
            )

        message = user_messages.get(
            evidence.message_id
        )

        if message is None:
            raise AnalysisValidationError(
                f"Invalid evidence message ID: "
                f"{evidence.message_id}"
            )

        if (
            not evidence.quote.strip()
            or evidence.quote not in message["text"]
        ):
            raise AnalysisValidationError(
                f"Evidence quote not found: "
                f"{evidence.quote}"
            )

    def normalize_learning_topics(
        self,
        result,
        audio_available=False,
    ):
        try:
            return learning_topic_registry.normalize_analysis(
                result,
                audio_available=audio_available,
            )

        except LearningTopicRegistryError as error:
            raise AnalysisValidationError(
                str(error)
            ) from error
    
    def validate_result(self, result, input_data):
        audio_available = input_data["audio_available"]

        user_messages = {
            message["message_id"]: message
            for message in input_data["messages"]
            if message["speaker"] == "user"
            and message["text"].strip()
        }

        corrected_ids = set()

        for message in result.corrected_messages:
            original = user_messages.get(
                message.message_id
            )

            if original is None:
                raise AnalysisValidationError(
                    f"Invalid corrected message ID: "
                    f"{message.message_id}"
                )

            if message.message_id in corrected_ids:
                raise AnalysisValidationError(
                    f"Duplicate corrected message: "
                    f"{message.message_id}"
                )

            if message.original != original["text"]:
                raise AnalysisValidationError(
                    f"Original transcription modified: "
                    f"{message.message_id}"
                )

            corrected_ids.add(message.message_id)

        if corrected_ids != set(user_messages):
            raise AnalysisValidationError(
                "Some student messages are missing"
            )

        for mistake in result.mistakes:
            if not audio_available:
                if mistake.category == ErrorCategory.PRONUNCIATION:
                    raise AnalysisValidationError(
                        "Pronunciation requires audio"
                    )

                self.validate_evidence(
                    mistake.evidence,
                    user_messages,
                )

            if (
                not mistake.original.strip()
                or mistake.original not in mistake.evidence.quote
            ):
                raise AnalysisValidationError(
                    "Mistake does not match evidence"
                )

        for usage in result.correct_usages:
            if not audio_available:
                self.validate_evidence(
                    usage.evidence,
                    user_messages,
                )

            if (
                not usage.expression.strip()
                or usage.expression not in usage.evidence.quote
            ):
                raise AnalysisValidationError(
                    "Correct usage does not match evidence"
                )

        if audio_available:
            try:
                return audio_validator.validate(
                    result=result,
                    messages=input_data["messages"],
                    duration_seconds=(
                        input_data["audio_metadata"][
                            "duration_seconds"
                        ]
                    ),
                    speech_activity=input_data.get(
                        "speech_activity", {}
                    ),
                )

            except AudioValidationError as error:
                raise AnalysisValidationError(
                    str(error)
                ) from error

        pronunciation = result.assessment.pronunciation

        if (
            pronunciation.score is not None
            or pronunciation.estimated_level is not None
            or pronunciation.confidence != 0
        ):
            raise AnalysisValidationError(
                "Pronunciation cannot be assessed "
                "without audio"
            )

        metrics = result.assessment.fluency_metrics

        if (
            metrics.user_speaking_seconds is not None
            or metrics.words_per_minute is not None
        ):
            raise AnalysisValidationError(
                "Speaking duration and speed require "
                "audio measurements"
            )

        return result

    def generate_response(
        self,
        input_data,
        audio_info=None,
    ):
        content = json.dumps(
            input_data,
            ensure_ascii=False,
        )

        config = self.get_config(
            audio_available=audio_info is not None,
            target_aware=bool(
                input_data.get("learning_targets")
            ),
        )

        if audio_info is None:
            return self.client.models.generate_content(
                model=self.model,
                contents=content,
                config=config,
            )

        try:
            with self.audio_transfer.prepare_audio(
                audio_info
            ) as audio_part:
                return self.client.models.generate_content(
                    model=self.model,
                    contents=[
                        types.Part.from_text(text=content),
                        audio_part,
                    ],
                    config=config,
                )

        except AudioTransferError as error:
            raise AnalysisValidationError(
                f"Audio transfer failed: {error}"
            ) from error

    def analyze(self, session_id):
        input_data = self.prepare_input(
            session_id
        )

        audio_info = self.prepare_audio(
            session_id,
            input_data,
        )

        response = self.generate_response(
            input_data,
            audio_info,
        )

        if not response.text:
            raise AnalysisValidationError(
                "Empty analysis response"
            )

        result = ConversationAnalysis.model_validate_json(
            response.text
        )

        validation_warnings = (
            self.normalize_learning_topics(
                result,
                input_data["audio_available"],
            )
        )

        result = self.validate_result(
            result,
            input_data,
        )

        learning_data = learning_data_validator.validate(
            session_id=session_id,
            result=result,
            messages=input_data["messages"],
        )

        usage = {}

        if response.usage_metadata:
            usage = response.usage_metadata.model_dump(
                mode="json",
                exclude_none=True,
            )

        return AnalysisRecord(
            session_id=session_id,
            model=self.model,
            created_at=datetime.now(
                timezone.utc
            ).isoformat(),
            schema_version="1.2",
            prompt_version=get_analysis_prompt_version(
                audio_available=input_data["audio_available"],
                target_aware=bool(
                    input_data.get("learning_targets")
                ),
            ),
            topic_catalog_version=(
                learning_topic_registry.version
            ),
            validation_warnings=validation_warnings,
            audio_analyzed=input_data["audio_available"],
            usage=usage,
            result=result,
            learning_data=learning_data,
        )

    def close(self):
        self.client.close()