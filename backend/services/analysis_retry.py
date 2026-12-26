import logging
import time

import httpx
from google.genai import errors
from pydantic import ValidationError

from ..config import settings
from .conversation_analyzer import (
    AnalysisValidationError,
    ConversationAnalyzer,
)
from .analysis_usage import (
    AnalysisQuotaError,
    analysis_usage,
)


logger = logging.getLogger(__name__)


class AnalysisRetry:
    def __init__(
        self,
        analyzer_factory=None,
        sleep=None,
        usage=None,
    ):
        self.analyzer_factory = (
            analyzer_factory or ConversationAnalyzer
        )

        self.sleep = sleep or time.sleep
        self.usage = usage or analysis_usage

        self.models = list(
            dict.fromkeys(
                model
                for model in [
                    settings.gemini_analysis_model,
                    settings.gemini_analysis_fallback_model,
                    settings.gemini_analysis_secondary_fallback_model,
                ]
                if model
            )
        )

        self.max_attempts = (
            settings.analysis_max_attempts_per_model
        )

        self.initial_delay = (
            settings.analysis_retry_initial_delay
        )

        self.max_delay = (
            settings.analysis_retry_max_delay
        )

        self.backoff_factor = (
            settings.analysis_retry_backoff_factor
        )

        if not self.models:
            raise ValueError(
                "No analysis models configured"
            )

        if self.max_attempts < 1:
            raise ValueError(
                "Analysis attempts must be at least one"
            )

        if (
            self.initial_delay < 0
            or self.max_delay < 0
            or self.backoff_factor < 1
        ):
            raise ValueError(
                "Invalid retry configuration"
            )

        self.model = self.models[0]
        self.attempts = []

    def is_retryable(self, error):
        if isinstance(error, errors.APIError):
            return error.code in (
                500, 502, 503, 504
            )

        return isinstance(
            error,
            (
                TimeoutError,
                ConnectionError,
                httpx.TimeoutException,
                httpx.NetworkError,
                AnalysisValidationError,
                ValidationError,
            ),
        )

    def get_delay(self, attempt):
        return min(
            self.initial_delay
            * self.backoff_factor ** (attempt - 1),
            self.max_delay,
        )

    def analyze(self, session_id):
        self.attempts = []
        self.model = self.models[0]

        last_error = None

        for model_index, model in enumerate(self.models):
            for attempt in range(
                1,
                self.max_attempts + 1,
            ):
                analyzer = None

                try:
                    request_id = self.usage.register_request(
                        model
                    )

                except AnalysisQuotaError as error:
                    if last_error is None:
                        last_error = error

                    logger.info(
                        "Analysis model temporarily blocked: %s",
                        model,
                    )

                    break

                self.model = model

                attempt_info = {
                    "model": model,
                    "attempt": attempt,
                    "status": "processing",
                }

                self.attempts.append(attempt_info)

                try:
                    analyzer = self.analyzer_factory(
                        model=model
                    )

                    record = analyzer.analyze(session_id)

                except Exception as error:
                    last_error = error

                    attempt_info["status"] = "failed"

                    attempt_info["error_type"] = (
                        type(error).__name__
                    )

                    error_code = None

                    if isinstance(error, errors.APIError):
                        error_code = error.code

                        attempt_info["error_code"] = (
                            error_code
                        )

                    self.usage.finish_request(
                        request_id,
                        error_code=error_code,
                        success=False,
                    )

                    if error_code in (429, 503):
                        logger.warning(
                            "Analysis model %s unavailable "
                            "(status %s). Trying fallback.",
                            model,
                            error_code,
                        )

                        break

                    if not self.is_retryable(error):
                        raise

                    logger.warning(
                        "Analysis attempt %s failed for model %s",
                        attempt,
                        model,
                    )

                else:
                    self.usage.finish_request(
                        request_id,
                        usage=record.usage,
                        success=True,
                    )

                    attempt_info["status"] = "completed"

                    return record

                finally:
                    if analyzer is not None:
                        try:
                            analyzer.close()

                        except Exception:
                            logger.warning(
                                "Could not close analysis client"
                            )

                has_next_attempt = (
                    attempt < self.max_attempts
                )

                has_next_model = (
                    model_index < len(self.models) - 1
                )

                if has_next_attempt:
                    self.sleep(
                        self.get_delay(attempt)
                    )

                elif has_next_model:
                    self.sleep(
                        min(
                            self.initial_delay,
                            self.max_delay,
                        )
                    )

        if last_error is not None:
            raise last_error

        raise RuntimeError(
            "No analysis model available"
        )

    def close(self):
        pass