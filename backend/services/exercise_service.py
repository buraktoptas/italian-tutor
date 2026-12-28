import unicodedata

from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from ..models.exercise import (
    ExerciseAttempt,
    ExerciseResultStatus,
)
from ..models.lesson import ExerciseType

from .learning_topic_registry import (
    learning_topic_registry,
)
from .lesson_storage import lesson_storage
from .analysis_retry import AnalysisRetry
from .analysis_runner import analysis_lock
from .exercise_reviewer import ExerciseReviewer

BASE_DIR = Path(__file__).resolve().parents[2]


class ExerciseService:
    MAX_ANSWER_LENGTH = 2000
    MIN_REVIEW_CONFIDENCE = 0.75

    def __init__(
        self,
        lessons=None,
        base_dir=None,
    ):
        self.lessons = (
            lessons
            if lessons is not None
            else lesson_storage
        )

        self.base_dir = Path(
            base_dir
            if base_dir is not None
            else BASE_DIR / "data" / "exercise_attempts"
        )

    def normalize_answer(
        self,
        answer,
        sentence=False,
    ):
        answer = unicodedata.normalize(
            "NFC",
            answer,
        )

        answer = answer.replace(
            "\u2019",
            "'",
        )

        answer = " ".join(
            answer.split()
        ).casefold()

        if (
            sentence
            and answer.endswith(".")
            and not answer.endswith("..")
        ):
            answer = answer[:-1].rstrip()

        return answer

    def evaluate(self, exercise, answer):
        if not isinstance(answer, str):
            raise ValueError(
                "Answer must be text"
            )

        if not answer.strip():
            raise ValueError(
                "Answer cannot be empty"
            )

        if len(answer) > self.MAX_ANSWER_LENGTH:
            raise ValueError(
                "Answer is too long"
            )

        sentence = (
            exercise.exercise_type
            == ExerciseType.SENTENCE_PRODUCTION
        )

        normalized_answer = self.normalize_answer(
            answer,
            sentence=sentence,
        )

        if not normalized_answer:
            raise ValueError(
                "Answer cannot be empty"
            )

        accepted_answers = {
            self.normalize_answer(
                item,
                sentence=sentence,
            )
            for item in exercise.answers
        }

        if exercise.exercise_type == (
            ExerciseType.MULTIPLE_CHOICE
        ):
            valid_options = {
                self.normalize_answer(option)
                for option in exercise.options
            }

            if normalized_answer not in valid_options:
                raise ValueError(
                    "Answer must match an available option"
                )

            if normalized_answer in accepted_answers:
                return ExerciseResultStatus.CORRECT

            return ExerciseResultStatus.INCORRECT

        if normalized_answer in accepted_answers:
            return ExerciseResultStatus.CORRECT

        return ExerciseResultStatus.NEEDS_REVIEW

    def get_lesson(self, topic_id, lesson_id):
        lesson = self.lessons.get_lesson(
            topic_id,
            lesson_id,
        )

        if lesson is None:
            raise ValueError(
                "Lesson not found"
            )

        return lesson

    def get_attempts_path(
        self,
        topic_id,
        lesson_id,
    ):
        learning_topic_registry.require_topic(
            topic_id
        )

        if str(UUID(lesson_id)) != lesson_id:
            raise ValueError(
                "Invalid lesson ID"
            )

        return (
            self.base_dir
            / topic_id
            / lesson_id
        )

    def save_attempt(
        self,
        attempt,
        replace=False,
    ):
        if str(UUID(attempt.attempt_id)) != attempt.attempt_id:
            raise ValueError(
                "Invalid attempt ID"
            )

        directory = self.get_attempts_path(
            attempt.topic_id,
            attempt.lesson_id,
        )

        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        path = (
            directory
            / f"{attempt.attempt_id}.json"
        )

        if path.exists() and not replace:
            raise ValueError(
                "Exercise attempt already exists"
            )

        if replace and not path.exists():
            raise ValueError(
                "Exercise attempt not found"
            )

        temporary_path = path.with_suffix(
            f".{uuid4().hex}.tmp"
        )

        try:
            temporary_path.write_text(
                attempt.model_dump_json(indent=2),
                encoding="utf-8",
            )

            temporary_path.replace(path)

        finally:
            temporary_path.unlink(
                missing_ok=True
            )

        return attempt

    def submit_answer(
        self,
        topic_id,
        lesson_id,
        exercise_index,
        answer,
    ):
        lesson = self.get_lesson(
            topic_id,
            lesson_id,
        )

        exercises = lesson.content.exercises

        if (
            isinstance(exercise_index, bool)
            or not isinstance(exercise_index, int)
            or not 0 <= exercise_index < len(exercises)
        ):
            raise ValueError(
                "Invalid exercise index"
            )

        exercise = exercises[
            exercise_index
        ]

        status = self.evaluate(
            exercise,
            answer,
        )

        attempt = ExerciseAttempt(
            attempt_id=str(uuid4()),
            topic_id=topic_id,
            lesson_id=lesson_id,
            exercise_index=exercise_index,
            exercise_type=exercise.exercise_type,
            submitted_at=datetime.now(
                timezone.utc
            ).isoformat(),
            answer=answer,
            status=status,
            expected_answers=exercise.answers,
            explanation_tr=exercise.explanation_tr,
        )

        return self.save_attempt(
            attempt
        )

    def get_attempts(
        self,
        topic_id,
        lesson_id,
    ):
        directory = self.get_attempts_path(
            topic_id,
            lesson_id,
        )

        attempts = []

        for path in directory.glob("*.json"):
            attempt = (
                ExerciseAttempt.model_validate_json(
                    path.read_text(
                        encoding="utf-8"
                    )
                )
            )

            if (
                attempt.topic_id != topic_id
                or attempt.lesson_id != lesson_id
                or attempt.attempt_id != path.stem
            ):
                raise ValueError(
                    "Stored exercise attempt mismatch"
                )

            attempts.append(attempt)

        return sorted(
            attempts,
            key=lambda attempt: (
                attempt.submitted_at,
                attempt.attempt_id,
            ),
        )
        
    def get_attempt(
        self,
        topic_id,
        lesson_id,
        attempt_id,
    ):
        if str(UUID(attempt_id)) != attempt_id:
            raise ValueError(
                "Invalid attempt ID"
            )

        attempts = self.get_attempts(
            topic_id,
            lesson_id,
        )

        attempt = next(
            (
                item
                for item in attempts
                if item.attempt_id == attempt_id
            ),
            None,
        )

        if attempt is None:
            raise ValueError(
                "Exercise attempt not found"
            )

        return attempt

    def get_review_status(self, result):
        if (
            result.confidence
            < self.MIN_REVIEW_CONFIDENCE
        ):
            return ExerciseResultStatus.NEEDS_REVIEW

        if result.status == (
            ExerciseResultStatus.CORRECT
        ):
            if any(
                value is False
                for value in [
                    result.grammar_correct,
                    result.meaning_preserved,
                    result.target_requirement_met,
                ]
            ):
                return (
                    ExerciseResultStatus.NEEDS_REVIEW
                )

        elif result.status == (
            ExerciseResultStatus.INCORRECT
        ):
            if not any(
                value is False
                for value in [
                    result.grammar_correct,
                    result.meaning_preserved,
                    result.target_requirement_met,
                ]
            ):
                return (
                    ExerciseResultStatus.NEEDS_REVIEW
                )

        return result.status

    def review_attempt(
        self,
        topic_id,
        lesson_id,
        attempt_id,
        retry_factory=None,
    ):
        attempt = self.get_attempt(
            topic_id,
            lesson_id,
            attempt_id,
        )

        if (
            attempt.status
            != ExerciseResultStatus.NEEDS_REVIEW
            or attempt.review is not None
        ):
            return attempt

        if not analysis_lock.acquire(
            blocking=False
        ):
            raise RuntimeError(
                "Another AI task is already running"
            )

        retry = None

        try:
            attempt = self.get_attempt(
                topic_id,
                lesson_id,
                attempt_id,
            )

            if (
                attempt.status
                != ExerciseResultStatus.NEEDS_REVIEW
                or attempt.review is not None
            ):
                return attempt

            lesson = self.get_lesson(
                topic_id,
                lesson_id,
            )

            if not (
                0 <= attempt.exercise_index
                < len(lesson.content.exercises)
            ):
                raise ValueError(
                    "Invalid stored exercise index"
                )

            exercise = lesson.content.exercises[
                attempt.exercise_index
            ]

            factory = (
                retry_factory
                if retry_factory is not None
                else AnalysisRetry
            )

            retry = factory(
                analyzer_factory=lambda model: (
                    ExerciseReviewer(
                        attempt=attempt,
                        exercise=exercise,
                        model=model,
                    )
                )
            )

            review = retry.analyze(
                attempt.attempt_id
            )

            if review.attempt_id != attempt.attempt_id:
                raise ValueError(
                    "Exercise review attempt mismatch"
                )

            updated = attempt.model_copy(
                update={
                    "status": self.get_review_status(
                        review.result
                    ),
                    "evaluation_method": "ai",
                    "review": review,
                }
            )

            return self.save_attempt(
                updated,
                replace=True,
            )

        finally:
            try:
                if retry is not None:
                    retry.close()

            finally:
                analysis_lock.release()

    def get_progress(
        self,
        topic_id,
        lesson_id,
    ):
        lesson = self.get_lesson(
            topic_id,
            lesson_id,
        )

        attempts = self.get_attempts(
            topic_id,
            lesson_id,
        )

        total_exercises = len(
            lesson.content.exercises
        )

        latest_attempts = {}

        for attempt in attempts:
            if not (
                0 <= attempt.exercise_index
                < total_exercises
            ):
                raise ValueError(
                    "Invalid stored exercise index"
                )

            latest_attempts[
                attempt.exercise_index
            ] = attempt

        correct = sum(
            attempt.status
            == ExerciseResultStatus.CORRECT
            for attempt in latest_attempts.values()
        )

        incorrect = sum(
            attempt.status
            == ExerciseResultStatus.INCORRECT
            for attempt in latest_attempts.values()
        )

        needs_review = sum(
            attempt.status
            == ExerciseResultStatus.NEEDS_REVIEW
            for attempt in latest_attempts.values()
        )

        evaluated = correct + incorrect

        attempted = len(latest_attempts)

        return {
            "topic_id": topic_id,
            "lesson_id": lesson_id,
            "total_exercises": total_exercises,
            "attempted_exercises": attempted,
            "total_attempts": len(attempts),
            "correct_exercises": correct,
            "incorrect_exercises": incorrect,
            "needs_review": needs_review,
            "unanswered_exercises": (
                total_exercises - attempted
            ),
            "accuracy": (
                round(
                    correct / evaluated * 100,
                    2,
                )
                if evaluated
                else None
            ),
            "completion_percentage": (
                round(
                    attempted / total_exercises * 100,
                    2,
                )
                if total_exercises
                else 0
            ),
            "all_answered": (
                attempted == total_exercises
            ),
            "all_evaluated": (
                attempted == total_exercises
                and needs_review == 0
            ),
        }


exercise_service = ExerciseService()