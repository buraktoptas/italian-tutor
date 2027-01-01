import json

from datetime import datetime, timezone

from google import genai
from google.genai import types

from ..config import settings

from ..models.vocabulary_enrichment import (
    VocabularyEnrichmentContent,
    VocabularyEnrichmentRecord,
)

from ..prompts.vocabulary_enrichment import (
    VOCABULARY_ENRICHMENT_PROMPT,
    VOCABULARY_ENRICHMENT_PROMPT_VERSION,
)

from .conversation_analyzer import (
    AnalysisValidationError,
)


class VocabularyEnricher:
    def __init__(
        self,
        expression,
        model=None,
    ):
        self.expression = expression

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

    def get_config(self):
        return types.GenerateContentConfig(
            system_instruction=(
                VOCABULARY_ENRICHMENT_PROMPT
            ),
            response_mime_type="application/json",
            response_json_schema=(
                VocabularyEnrichmentContent
                .model_json_schema()
            ),
            temperature=0.2,
        )

    def analyze(self, expression):
        if expression != self.expression:
            raise ValueError(
                "Vocabulary expression mismatch"
            )

        response = self.client.models.generate_content(
            model=self.model,
            contents=json.dumps(
                {
                    "expression_it": self.expression,
                },
                ensure_ascii=False,
            ),
            config=self.get_config(),
        )

        if not response.text:
            raise AnalysisValidationError(
                "Empty vocabulary response"
            )

        content = (
            VocabularyEnrichmentContent
            .model_validate_json(response.text)
        )

        usage = {}

        if response.usage_metadata:
            usage = (
                response.usage_metadata.model_dump(
                    mode="json",
                    exclude_none=True,
                )
            )

        return VocabularyEnrichmentRecord(
            prompt_version=(
                VOCABULARY_ENRICHMENT_PROMPT_VERSION
            ),
            expression=self.expression,
            model=self.model,
            created_at=datetime.now(
                timezone.utc
            ).isoformat(),
            content=content,
            usage=usage,
        )

    def close(self):
        self.client.close()