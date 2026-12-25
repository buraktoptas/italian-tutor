from google import genai
from google.genai import types
from pydantic import BaseModel

from backend.config import settings


class AnalysisResult(BaseModel):
    original: str
    corrected: str
    natural: str
    explanation: str
    grammar_topics: list[str]


def main():
    with genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=30000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    ) as client:
        print(f"Testing model: {settings.gemini_analysis_model}", flush=True)
        response = client.models.generate_content(
            model=settings.gemini_analysis_model,
            contents=(
                "Analyze this Italian sentence: "
                "'Ieri ho andato al supermercato perché "
                "avevo bisogno comprare alcune cose.' "
                "Explain the mistakes in Turkish."
            ),
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=AnalysisResult,
            ),
        )

        result = AnalysisResult.model_validate_json(response.text)
        print(result.model_dump_json(indent=2))
        print(response.usage_metadata)


if __name__ == "__main__":
    main()