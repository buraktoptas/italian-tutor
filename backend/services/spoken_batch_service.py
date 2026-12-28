import logging

from uuid import uuid4

from ..models.spoken_exercise import (
    SpokenExerciseType,
)
from .analysis_retry import AnalysisRetry
from .analysis_runner import analysis_lock
from .conversation_analyzer import (
    AnalysisValidationError,
)
from .spoken_batch_reviewer import (
    SpokenBatchReviewer,
)
from .spoken_exercise_storage import (
    spoken_exercise_storage,
)
from .spoken_review_service import (
    SpokenReviewService,
)


logger = logging.getLogger(__name__)


class SpokenBatchService:
    MIN_BATCH_SIZE = 2

    MAX_BATCH_SIZE = 5

    def __init__(
        self,
        storage=None,
        reviews=None,
        retry_factory=None,
        reviewer_factory=None,
    ):
        self.storage = (
            storage
            if storage is not None
            else spoken_exercise_storage
        )

        self.reviews = (
            reviews
            if reviews is not None
            else SpokenReviewService(
                storage=self.storage
            )
        )

        self.retry_factory = (
            retry_factory
            if retry_factory is not None
            else AnalysisRetry
        )

        self.reviewer_factory = (
            reviewer_factory
            if reviewer_factory is not None
            else SpokenBatchReviewer
        )

    def validate_attempts(
        self,
        attempt_ids,
    ):
        if not (
            self.MIN_BATCH_SIZE
            <= len(attempt_ids)
            <= self.MAX_BATCH_SIZE
        ):
            raise ValueError(
                "Invalid spoken batch size"
            )

        if len(attempt_ids) != len(
            set(attempt_ids)
        ):
            raise ValueError(
                "Duplicate spoken attempt IDs"
            )

        for attempt_id in attempt_ids:
            attempt = self.storage.get_attempt(
                attempt_id
            )

            if (
                attempt.task.exercise_type
                != SpokenExerciseType.PRONUNCIATION
            ):
                raise ValueError(
                    "Batch review requires "
                    "pronunciation exercises"
                )

    def get_cached_reviews(
        self,
        attempt_ids,
    ):
        cached = {}

        pending = []

        for attempt_id in attempt_ids:
            record = self.reviews.get_review(
                attempt_id
            )

            if record is None:
                pending.append(
                    attempt_id
                )

            else:
                cached[
                    attempt_id
                ] = record

        return cached, pending

    def save_batch(
        self,
        record,
        batch_id,
        attempt_ids,
    ):
        if record.batch_id != batch_id:
            raise AnalysisValidationError(
                "Spoken batch ID mismatch"
            )

        result_ids = [
            item.attempt_id
            for item in record.result.items
        ]

        if (
            len(result_ids)
            != len(set(result_ids))
            or set(result_ids)
            != set(attempt_ids)
        ):
            raise AnalysisValidationError(
                "Spoken batch result mismatch"
            )

        for attempt_id in attempt_ids:
            if self.reviews.get_review(
                attempt_id
            ) is not None:
                raise ValueError(
                    "Spoken review already exists"
                )

        directory = (
            self.storage.get_attempt_path(
                attempt_ids[0]
            ).parent
            / "_batches"
        )

        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        path = (
            directory
            / f"{batch_id}.json"
        )

        if path.exists():
            raise ValueError(
                "Spoken batch already exists"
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

    def run_retry(
        self,
        analyzer_factory,
        identifier,
    ):
        retry = self.retry_factory(
            analyzer_factory=analyzer_factory
        )

        try:
            return retry.analyze(
                identifier
            )

        finally:
            try:
                retry.close()

            except Exception:
                logger.warning(
                    "Could not close "
                    "spoken batch retry client"
                )

    def build_result(
        self,
        attempt_ids,
        cached_count,
        new_review_count,
        batch_id=None,
        usage=None,
    ):
        records = [
            self.reviews.get_review(
                attempt_id
            )
            for attempt_id in attempt_ids
        ]

        if any(
            record is None
            for record in records
        ):
            raise ValueError(
                "Spoken review unavailable"
            )

        return {
            "requested_count": len(
                attempt_ids
            ),
            "cached_count": cached_count,
            "new_review_count": new_review_count,
            "batch_id": batch_id,
            "usage": usage or {},
            "reviews": [
                record.model_dump(
                    mode="json"
                )
                for record in records
            ],
        }

    def review_attempts(
        self,
        attempt_ids,
    ):
        attempt_ids = list(
            attempt_ids
        )

        self.validate_attempts(
            attempt_ids
        )

        cached, pending = (
            self.get_cached_reviews(
                attempt_ids
            )
        )

        if not pending:
            return self.build_result(
                attempt_ids=attempt_ids,
                cached_count=len(cached),
                new_review_count=0,
            )

        if not analysis_lock.acquire(
            blocking=False
        ):
            raise RuntimeError(
                "Another AI task is already running"
            )

        try:
            cached, pending = (
                self.get_cached_reviews(
                    attempt_ids
                )
            )

            if not pending:
                return self.build_result(
                    attempt_ids=attempt_ids,
                    cached_count=len(cached),
                    new_review_count=0,
                )

            if len(pending) == 1:
                attempt_id = pending[0]

                record = self.run_retry(
                    analyzer_factory=lambda model: (
                        self.reviews.reviewer_factory(
                            model=model,
                            storage=self.storage,
                        )
                    ),
                    identifier=attempt_id,
                )

                if (
                    record.attempt_id
                    != attempt_id
                ):
                    raise AnalysisValidationError(
                        "Spoken review attempt mismatch"
                    )

                self.reviews.save_review(
                    record
                )

                return self.build_result(
                    attempt_ids=attempt_ids,
                    cached_count=len(cached),
                    new_review_count=1,
                    usage=record.usage,
                )

            batch_id = str(uuid4())

            record = self.run_retry(
                analyzer_factory=lambda model: (
                    self.reviewer_factory(
                        attempt_ids=pending,
                        model=model,
                        storage=self.storage,
                    )
                ),
                identifier=batch_id,
            )

            self.save_batch(
                record,
                batch_id,
                pending,
            )

            return self.build_result(
                attempt_ids=attempt_ids,
                cached_count=len(cached),
                new_review_count=len(pending),
                batch_id=batch_id,
                usage=record.usage,
            )

        finally:
            analysis_lock.release()


spoken_batch_service = SpokenBatchService()