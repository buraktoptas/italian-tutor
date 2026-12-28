import logging

from uuid import uuid4

from ..models.spoken_review import (
    SpokenReviewRecord,
)
from .analysis_retry import AnalysisRetry
from .analysis_runner import analysis_lock
from .spoken_exercise_storage import (
    spoken_exercise_storage,
)
from .spoken_reviewer import SpokenReviewer
from ..models.spoken_batch_review import (
    SpokenBatchReviewRecord,
)

logger = logging.getLogger(__name__)


class SpokenReviewService:
    def __init__(
        self,
        storage=None,
        retry_factory=None,
        reviewer_factory=None,
    ):
        self.storage = (
            storage
            if storage is not None
            else spoken_exercise_storage
        )

        self.retry_factory = (
            retry_factory
            if retry_factory is not None
            else AnalysisRetry
        )

        self.reviewer_factory = (
            reviewer_factory
            if reviewer_factory is not None
            else SpokenReviewer
        )

    def get_batch_review(
        self,
        attempt_id,
    ):
        directory = (
            self.storage.get_attempt_path(
                attempt_id
            ).parent
            / "_batches"
        )

        for path in directory.glob("*.json"):
            batch = (
                SpokenBatchReviewRecord.model_validate_json(
                    path.read_text(
                        encoding="utf-8"
                    )
                )
            )

            if batch.batch_id != path.stem:
                raise ValueError(
                    "Stored batch ID mismatch"
                )

            for item in batch.result.items:
                if item.attempt_id == attempt_id:
                    return SpokenReviewRecord(
                        attempt_id=attempt_id,
                        model=batch.model,
                        created_at=batch.created_at,
                        prompt_version=batch.prompt_version,
                        batch_id=batch.batch_id,
                        result=item.result,
                        usage={},
                    )

        return None

    def get_review_path(
        self,
        attempt_id,
    ):
        return (
            self.storage.get_attempt_path(
                attempt_id
            )
            / "review.json"
        )

    def get_review(
        self,
        attempt_id,
    ):
        self.storage.get_attempt(
            attempt_id
        )

        path = self.get_review_path(
            attempt_id
        )

        if not path.is_file():
            return self.get_batch_review(
                attempt_id
            )

        record = (
            SpokenReviewRecord.model_validate_json(
                path.read_text(
                    encoding="utf-8"
                )
            )
        )

        if record.attempt_id != attempt_id:
            raise ValueError(
                "Stored spoken review mismatch"
            )

        return record

    def save_review(
        self,
        record,
    ):
        self.storage.get_attempt(
            record.attempt_id
        )

        path = self.get_review_path(
            record.attempt_id
        )

        if self.get_review(
            record.attempt_id
        ) is not None:
            raise ValueError(
                "Spoken review already exists"
            )

        temporary_path = path.with_suffix(
            f".{uuid4().hex}.tmp"
        )

        try:
            temporary_path.write_text(
                record.model_dump_json(
                    indent=2
                ),
                encoding="utf-8",
            )

            temporary_path.replace(path)

        finally:
            temporary_path.unlink(
                missing_ok=True
            )

        return record

    def review_attempt(
        self,
        attempt_id,
    ):
        existing = self.get_review(
            attempt_id
        )

        if existing is not None:
            return existing

        if not analysis_lock.acquire(
            blocking=False
        ):
            raise RuntimeError(
                "Another AI task is already running"
            )

        retry = None

        try:
            existing = self.get_review(
                attempt_id
            )

            if existing is not None:
                return existing

            retry = self.retry_factory(
                analyzer_factory=lambda model: (
                    self.reviewer_factory(
                        model=model,
                        storage=self.storage,
                    )
                )
            )

            record = retry.analyze(
                attempt_id
            )

            if record.attempt_id != attempt_id:
                raise ValueError(
                    "Spoken review attempt mismatch"
                )

            return self.save_review(
                record
            )

        finally:
            try:
                if retry is not None:
                    retry.close()

            except Exception:
                logger.warning(
                    "Could not close spoken review client"
                )

            finally:
                analysis_lock.release()

    def get_status(
        self,
        attempt_id,
    ):
        record = self.get_review(
            attempt_id
        )

        if record is None:
            return {
                "attempt_id": attempt_id,
                "status": "pending",
                "review_available": False,
                "model": None,
                "usage": {},
            }

        return {
            "attempt_id": attempt_id,
            "status": record.result.status.value,
            "review_available": True,
            "model": record.model,
            "usage": record.usage,
        }


spoken_review_service = SpokenReviewService()