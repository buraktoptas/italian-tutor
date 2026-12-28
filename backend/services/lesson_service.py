from ..models.lesson import LessonContext
from ..models.learning_priority import PracticeExample

from .analysis_retry import AnalysisRetry
from .analysis_runner import analysis_lock
from .cefr_progress import cefr_progress
from .error_memory import error_memory
from .learner_profile import learner_profile
from .learning_topic_registry import (
    learning_topic_registry,
)
from .lesson_generator import LessonGenerator
from .lesson_storage import lesson_storage


class LessonService:
    MAX_SOURCE_ERRORS = 5

    def __init__(
        self,
        storage=None,
        retry_factory=None,
    ):
        self.storage = (
            storage
            if storage is not None
            else lesson_storage
        )

        self.retry_factory = (
            retry_factory
            if retry_factory is not None
            else AnalysisRetry
        )

    def get_source_errors(self, topic_id, memory):
        history = memory.get_topic(topic_id)

        if history is None:
            return []

        examples = []

        seen = set()

        occurrences = sorted(
            history.occurrences,
            key=lambda occurrence: (
                occurrence.observed_at,
                occurrence.attempt_id,
            ),
            reverse=True,
        )

        for occurrence in occurrences:
            key = (
                occurrence.original,
                occurrence.corrected,
            )

            if key in seen:
                continue

            seen.add(key)

            examples.append(
                PracticeExample(
                    original=occurrence.original,
                    corrected=occurrence.corrected,
                    natural_alternative=(
                        occurrence.natural_alternative
                    ),
                    explanation_tr=(
                        occurrence.explanation_tr
                    ),
                    session_id=occurrence.session_id,
                )
            )

            if (
                len(examples)
                >= self.MAX_SOURCE_ERRORS
            ):
                break

        return examples

    def build_context(
        self,
        topic_id,
        profile=None,
        memory=None,
        cefr=None,
    ):
        topic = (
            learning_topic_registry.require_topic(
                topic_id
            )
        )

        if profile is None and (
            memory is None or cefr is None
        ):
            profile = learner_profile.build_profile()

        if memory is None:
            memory = error_memory.build_memory(
                profile
            )

        if cefr is None:
            cefr = cefr_progress.build_report(
                profile
            )

        learner_level = (
            cefr.overall.estimated_level
            or cefr.overall.provisional_level
        )

        conversation_level = (
            cefr_progress.get_conversation_level(
                cefr.overall
            )
        )

        return LessonContext(
            topic_id=topic.topic_id,
            topic_name=topic.name_it,
            learner_level=learner_level,
            conversation_level=conversation_level,
            source_errors=self.get_source_errors(
                topic_id,
                memory,
            ),
        )

    def generate(self, topic_id, force=False):
        if not force:
            existing = self.storage.get_latest(
                topic_id
            )

            if existing is not None:
                return existing

        if not analysis_lock.acquire(
            blocking=False
        ):
            raise RuntimeError(
                "Another AI analysis or lesson "
                "generation is already running"
            )

        retry = None

        try:
            if not force:
                existing = self.storage.get_latest(
                    topic_id
                )

                if existing is not None:
                    return existing

            context = self.build_context(
                topic_id
            )

            retry = self.retry_factory(
                analyzer_factory=lambda model: (
                    LessonGenerator(
                        context=context,
                        model=model,
                    )
                )
            )

            record = retry.analyze(topic_id)

            if record.context != context:
                raise ValueError(
                    "Generated lesson context mismatch"
                )

            return self.storage.save(record)

        finally:
            try:
                if retry is not None:
                    retry.close()

            finally:
                analysis_lock.release()

    def get_lesson(
        self,
        topic_id,
        lesson_id=None,
    ):
        if lesson_id is None:
            return self.storage.get_latest(
                topic_id
            )

        return self.storage.get_lesson(
            topic_id,
            lesson_id,
        )

    def get_summary(self, topic_id):
        topic = (
            learning_topic_registry.require_topic(
                topic_id
            )
        )

        records = self.storage.list_lessons(
            topic_id
        )

        latest = records[0] if records else None

        return {
            "topic_id": topic.topic_id,
            "topic_name": topic.name_it,
            "topic_name_tr": topic.name_tr,
            "available": latest is not None,
            "lesson_count": len(records),
            "latest_lesson_id": (
                latest.lesson_id
                if latest is not None
                else None
            ),
            "personalized": (
                latest.context.personalized
                if latest is not None
                else False
            ),
        }


lesson_service = LessonService()