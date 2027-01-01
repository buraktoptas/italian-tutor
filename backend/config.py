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

    live_rpm_limit = int(os.getenv("LIVE_RPM_LIMIT", "5"))
    live_tpm_limit = int(os.getenv("LIVE_TPM_LIMIT", "65000"))
    live_rpd_limit = int(os.getenv("LIVE_RPD_LIMIT", "20"))

    max_session_minutes = int(os.getenv("MAX_SESSION_MINUTES", "30"))
    daily_goal_minutes = int(os.getenv("DAILY_GOAL_MINUTES", "15"))

    quota_warning_ratio = float(
        os.getenv("QUOTA_WARNING_RATIO", "0.70")
    )
    quota_critical_ratio = float(
        os.getenv("QUOTA_CRITICAL_RATIO", "0.85")
    )
    quota_protection_ratio = float(
        os.getenv("QUOTA_PROTECTION_RATIO", "0.95")
    )
    gemini_analysis_fallback_model = os.getenv(
        "GEMINI_ANALYSIS_FALLBACK_MODEL", ""
    )

    analysis_max_attempts_per_model = int(
        os.getenv("ANALYSIS_MAX_ATTEMPTS_PER_MODEL", "2")
    )

    analysis_retry_initial_delay = float(
        os.getenv("ANALYSIS_RETRY_INITIAL_DELAY", "2")
    )

    analysis_retry_max_delay = float(
        os.getenv("ANALYSIS_RETRY_MAX_DELAY", "30")
    )

    analysis_retry_backoff_factor = float(
        os.getenv("ANALYSIS_RETRY_BACKOFF_FACTOR", "2")
    )
    analysis_rpm_limit = int(
        os.getenv("ANALYSIS_RPM_LIMIT", "5")
    )

    analysis_tpm_limit = int(
        os.getenv("ANALYSIS_TPM_LIMIT", "250000")
    )

    analysis_rpd_limit = int(
        os.getenv("ANALYSIS_RPD_LIMIT", "20")
    )

    analysis_fallback_rpm_limit = int(
        os.getenv("ANALYSIS_FALLBACK_RPM_LIMIT", "5")
    )

    analysis_fallback_tpm_limit = int(
        os.getenv("ANALYSIS_FALLBACK_TPM_LIMIT", "250000")
    )

    analysis_fallback_rpd_limit = int(
        os.getenv("ANALYSIS_FALLBACK_RPD_LIMIT", "20")
    )

    analysis_quota_cooldown_seconds = int(
        os.getenv("ANALYSIS_QUOTA_COOLDOWN_SECONDS", "60")
    )
    analysis_queue_retry_delay_seconds = int(
        os.getenv("ANALYSIS_QUEUE_RETRY_DELAY_SECONDS", "900")
    )

    analysis_queue_max_attempts = int(
        os.getenv("ANALYSIS_QUEUE_MAX_ATTEMPTS", "3")
    )
    
    analysis_audio_enabled = (
        os.getenv("ANALYSIS_AUDIO_ENABLED", "true").lower()
        == "true"
    )

    analysis_audio_inline_max_bytes = int(
        os.getenv(
            "ANALYSIS_AUDIO_INLINE_MAX_BYTES",
            "10000000",
        )
    )

    analysis_audio_upload_timeout_seconds = int(
        os.getenv(
            "ANALYSIS_AUDIO_UPLOAD_TIMEOUT_SECONDS",
            "120",
        )
    )

    analysis_audio_poll_interval_seconds = float(
        os.getenv(
            "ANALYSIS_AUDIO_POLL_INTERVAL_SECONDS",
            "2",
        )
    )
    
    gemini_analysis_secondary_fallback_model = os.getenv(
        "GEMINI_ANALYSIS_SECONDARY_FALLBACK_MODEL", ""
    )

    analysis_secondary_fallback_rpm_limit = int(
        os.getenv(
            "ANALYSIS_SECONDARY_FALLBACK_RPM_LIMIT",
            "5",
        )
    )

    analysis_secondary_fallback_tpm_limit = int(
        os.getenv(
            "ANALYSIS_SECONDARY_FALLBACK_TPM_LIMIT",
            "250000",
        )
    )

    analysis_secondary_fallback_rpd_limit = int(
        os.getenv(
            "ANALYSIS_SECONDARY_FALLBACK_RPD_LIMIT",
            "20",
        )
    )

    analysis_server_cooldown_seconds = int(
        os.getenv(
            "ANALYSIS_SERVER_COOLDOWN_SECONDS",
            "120",
        )
    )
    analysis_auto_enabled = (
        os.getenv(
            "ANALYSIS_AUTO_ENABLED",
            "false",
        ).lower() == "true"
    )

    analysis_queue_poll_seconds = float(
        os.getenv(
            "ANALYSIS_QUEUE_POLL_SECONDS",
            "10",
        )
    )


settings = Settings()