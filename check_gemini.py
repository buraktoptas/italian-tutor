from google import genai

from backend.config import settings


def main():
    if not settings.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is missing")

    with genai.Client(api_key=settings.gemini_api_key) as client:
        for model in client.models.list():
            print(model.name, model.supported_actions)


if __name__ == "__main__":
    main()