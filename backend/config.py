import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    app_name = os.getenv("APP_NAME", "Italian Tutor")
    app_env = os.getenv("APP_ENV", "development")

    gemini_api_key = os.getenv("GEMINI_API_KEY")
    gemini_live_model = os.getenv("GEMINI_LIVE_MODEL")
    gemini_analysis_model = os.getenv("GEMINI_ANALYSIS_MODEL")

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))


settings = Settings()