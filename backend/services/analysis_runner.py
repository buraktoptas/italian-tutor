import logging
from threading import Lock

import httpx
from google.genai import errors
from pydantic import ValidationError

from .analysis_storage import analysis_storage
from .conversation_analyzer import (
    AnalysisValidationError,
    ConversationAnalyzer,
)
from .analysis_retry import AnalysisRetry
from .analysis_usage import AnalysisQuotaError
logger = logging.getLogger(__name__)

analysis_lock = Lock()


class AnalysisRunner:
    def __init__(
        self,
        storage=None,
        analyzer_factory=None,
    ):
        self.storage = storage or analysis_storage

        self.analyzer_factory = (
            analyzer_factory or AnalysisRetry
        )

    def classify_error(self, error):
        if isinstance(error, AnalysisQuotaError):
            return (
                "quota_exceeded",
                "Analysis quota temporarily unavailable.",
                True,
            )
        if isinstance(error, errors.APIError):
            code = error.code

            error_types = {
                400: (
                    "invalid_request",
                    "Invalid analysis request.",
                    False,
                ),
                401: (
                    "authentication_error",
                    "API authentication failed.",
                    False,
                ),
                403: (
                    "permission_denied",
                    "API access denied.",
                    False,
                ),
                404: (
                    "resource_not_found",
                    "Model or resource not found.",
                    False,
                ),
                429: (
                    "quota_exceeded",
                    "API quota exceeded.",
                    True,
                ),
                503: (
                    "server_unavailable",
                    "Analysis model temporarily unavailable.",
                    True,
                ),
            }

            if code in error_types:
                return error_types[code]

            if code in (500, 502, 504):
                return (
                    "server_error",
                    "Temporary API server error.",
                    True,
                )

            return (
                "api_error",
                f"API request failed with status {code}.",
                False,
            )

        if isinstance(
            error,
            (TimeoutError, httpx.TimeoutException),
        ):
            return (
                "timeout",
                "Analysis request timed out.",
                True,
            )

        if isinstance(
            error,
            (ConnectionError, httpx.NetworkError),
        ):
            return (
                "connection_error",
                "Could not connect to the analysis service.",
                True,
            )

        if isinstance(error, AnalysisValidationError):
            return (
                "analysis_validation_error",
                "Analysis evidence validation failed.",
                True,
            )

        if isinstance(error, ValidationError):
            return (
                "invalid_response",
                "Analysis response did not match the schema.",
                True,
            )

        if isinstance(error, OSError):
            return (
                "storage_error",
                "Could not access analysis files.",
                False,
            )

        if isinstance(error, ValueError):
            return (
                "invalid_input",
                "Invalid conversation data.",
                False,
            )

        return (
            "unexpected_error",
            "An unexpected analysis error occurred.",
            False,
        )

    def run(self, session_id):
        if not analysis_lock.acquire(blocking=False):
            raise RuntimeError(
                "Another analysis is already running"
            )

        analyzer = None

        try:
            self.storage.start_analysis(session_id)

            try:
                analyzer = self.analyzer_factory()

                record = analyzer.analyze(session_id)

                version = self.storage.save_analysis(
                    record
                )

                return {
                    "session_id": session_id,
                    "status": "completed",
                    "version": version,
                    "model": record.model,
                    "usage": record.usage,
                    "error": None,
                }

            except Exception as error:
                error_type, message, retryable = (
                    self.classify_error(error)
                )

                logger.warning(
                    "Analysis failed for session %s: %s",
                    session_id,
                    error_type,
                )

                self.storage.fail_analysis(
                    session_id=session_id,
                    error_type=error_type,
                    message=message,
                    retryable=retryable,
                )

                return {
                    "session_id": session_id,
                    "status": "failed",
                    "version": None,
                    "model": (
                        analyzer.model
                        if analyzer is not None
                        else None
                    ),
                    "usage": {},
                    "error": {
                        "type": error_type,
                        "message": message,
                        "retryable": retryable,
                    },
                }

        finally:
            try:
                if analyzer is not None:
                    analyzer.close()

            except Exception:
                logger.warning(
                    "Could not close analysis client"
                )

            finally:
                analysis_lock.release()


analysis_runner = AnalysisRunner()