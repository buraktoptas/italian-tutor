import json

from datetime import datetime, timezone
from uuid import uuid4

from google import genai
from google.genai import types

from ..config import settings
from ..models.lesson import (
    LessonContent,
    LessonRecord,
)
from ..prompts.lesson import (
    LESSON_PROMPT,
    LESSON_PROMPT_VERSION,
)
from .conversation_analyzer import (
    AnalysisValidationError,
)
from .learning_topic_registry import (
    learning_topic_registry,
)


class LessonGenerator:
    def __init__(self, context, model=None):
        self.context = context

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
        topic = learning_topic_registry.require_topic(
            self.context.topic_id
        )

        data = self.context.model_dump(
            mode="json",
            exclude_none=True,
        )

        data["topic_name_tr"] = topic.name_tr

        data["topic_description"] = topic.description

        data["introduced_level"] = (
            topic.introduced_level.value
        )

        data["source_errors"] = [
            example.model_dump(
                mode="json",
                exclude={"session_id"},
                exclude_none=True,
            )
            for example in self.context.source_errors
        ]

        return data

    def get_config(self):
        return types.GenerateContentConfig(
            system_instruction=LESSON_PROMPT,
            response_mime_type="application/json",
            response_json_schema=(
                LessonContent.model_json_schema()
            ),
            temperature=0.3,
        )

    def analyze(self, topic_id):
        if topic_id != self.context.topic_id:
            raise ValueError(
                "Lesson topic mismatch"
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
                "Empty lesson response"
            )

        content = LessonContent.model_validate_json(
            response.text
        )

        usage = {}

        if response.usage_metadata:
            usage = response.usage_metadata.model_dump(
                mode="json",
                exclude_none=True,
            )

        return LessonRecord(
            lesson_id=str(uuid4()),
            prompt_version=LESSON_PROMPT_VERSION,
            created_at=datetime.now(
                timezone.utc
            ).isoformat(),
            model=self.model,
            context=self.context,
            content=content,
            usage=usage,
        )

    def close(self):
        self.client.close()