from google import genai

from backend.config import settings


client = genai.Client(
    api_key=settings.gemini_api_key,
)

try:
    print(f"Model: {settings.gemini_analysis_model}")

    response = client.models.generate_content(
        model=settings.gemini_analysis_model,
        contents="Correct this Italian sentence: Ieri ho andato al supermercato.",
    )

    print(response.text)
    print(response.usage_metadata)

finally:
    client.close()