import logging

from datetime import datetime, timezone

from ..config import settings
from .analysis_runner import analysis_lock, analysis_runner
from .analysis_storage import analysis_storage
from .analysis_usage import analysis_usage
from .session_storage import session_storage


logger = logging.getLogger(__name__)


class AnalysisQueue:
    MIN_DURATION_SECONDS = 60
    MIN_USER_MESSAGES = 2
    def __init__(
        self,
        storage=None,
        analysis_store=None,
        runner=None,
        usage=None,
        clock=None,
    ):
        self.storage = storage or session_storage

        self.analysis_store = (
            analysis_store or analysis_storage
        )

        self.runner = runner or analysis_runner
        self.usage = usage or analysis_usage

        self.clock = clock or (
            lambda: datetime.now(timezone.utc)
        )

        self.retry_delay = (
            settings.analysis_queue_retry_delay_seconds
        )

        self.max_attempts = (
            settings.analysis_queue_max_attempts
        )

    def has_student_messages(self, session_id):
        messages = self.storage.get_transcript(
            session_id
        )

        user_message_count = sum(
            message["speaker"] == "user"
            and bool(message["text"].strip())
            for message in messages
        )

        return (
            user_message_count
            >= self.MIN_USER_MESSAGES
        )

    def is_retry_due(self, metadata):
        error = metadata.get("analysis_error") or {}

        if not error.get("retryable", False):
            return False

        attempts = metadata.get(
            "analysis_attempts", 0
        )

        if attempts >= self.max_attempts:
            return False

        failed_at = metadata.get(
            "analysis_failed_at"
        )

        if not failed_at:
            return True

        failed_at = datetime.fromisoformat(
            failed_at.replace("Z", "+00:00")
        )

        elapsed = (
            self.clock() - failed_at
        ).total_seconds()

        return elapsed >= self.retry_delay

    def is_eligible(self, metadata):
        if metadata["status"] not in (
            "completed",
            "interrupted",
        ):
            return False

        if (
            metadata.get("recording_finalized")
            is False
        ):
            return False

        if (
            metadata.get("duration_seconds") or 0
        ) < self.MIN_DURATION_SECONDS:
            return False

        if metadata.get("analysis_version") is not None:
            return False

        status = metadata.get(
            "analysis_status",
            "pending",
        )

        if status == "failed":
            if not self.is_retry_due(metadata):
                return False

        elif status != "pending":
            return False

        return self.has_student_messages(
            metadata["session_id"]
        )

    def get_pending_sessions(self):
        sessions = [
            metadata
            for metadata in self.storage.list_sessions()
            if self.is_eligible(metadata)
        ]

        return sorted(
            sessions,
            key=lambda session: session["started_at"],
        )

    def has_available_quota(self):
        return any(
            model["can_request"]
            for model in self.usage.get_all_usage()
        )

    def recover_interrupted_analyses(self):
        if not analysis_lock.acquire(blocking=False):
            return []

        recovered = []

        try:
            for metadata in self.storage.list_sessions():
                if metadata.get("analysis_status") != "processing":
                    continue

                if metadata["status"] == "in_progress":
                    continue

                session_id = metadata["session_id"]

                self.analysis_store.fail_analysis(
                    session_id=session_id,
                    error_type="analysis_interrupted",
                    message=(
                        "Analysis was interrupted before completion."
                    ),
                    retryable=True,
                )

                recovered.append(session_id)

                logger.info(
                    "Recovered interrupted analysis: %s",
                    session_id,
                )

            return recovered

        finally:
            analysis_lock.release()

    def process_next(self):
        if analysis_lock.locked():
            return None

        sessions = self.get_pending_sessions()

        if not sessions:
            return None

        if not self.has_available_quota():
            return None

        session_id = sessions[0]["session_id"]

        return self.runner.run(session_id)

    def get_status(self):
        sessions = self.storage.list_sessions()

        counts = {
            "pending": 0,
            "processing": 0,
            "completed": 0,
            "failed": 0,
        }

        for metadata in sessions:
            status = metadata.get(
                "analysis_status", "pending"
            )

            if status in counts:
                counts[status] += 1

        eligible = self.get_pending_sessions()

        return {
            **counts,
            "eligible": len(eligible),
            "quota_available": self.has_available_quota(),
            "next_session_id": (
                eligible[0]["session_id"]
                if eligible
                else None
            ),
        }


analysis_queue = AnalysisQueue()