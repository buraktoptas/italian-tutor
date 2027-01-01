from itertools import zip_longest

from ..models.speaking_practice import (
    SpeakingSuggestion,
)

from ..models.spoken_exercise import (
    SpokenExerciseTask,
    SpokenExerciseType,
)

from .analysis_storage import analysis_storage
from .error_memory import error_memory
from .lesson_service import lesson_service

from .spoken_exercise_storage import (
    spoken_exercise_storage,
)

from .vocabulary_memory import (
    vocabulary_memory,
)


class SpeakingPracticeService:
    MAX_TOPICS = 5
    MAX_WORDS = 25

    def __init__(
        self,
        errors=None,
        analyses=None,
        lessons=None,
        vocabulary=None,
        storage=None,
    ):
        self.errors = (
            errors if errors is not None
            else error_memory
        )

        self.analyses = (
            analyses if analyses is not None
            else analysis_storage
        )

        self.lessons = (
            lessons if lessons is not None
            else lesson_service
        )

        self.vocabulary = (
            vocabulary if vocabulary is not None
            else vocabulary_memory
        )

        self.storage = (
            storage if storage is not None
            else spoken_exercise_storage
        )

    @staticmethod
    def normalize(text):
        return " ".join(
            text.casefold().split()
        )

    def task_key(self, task):
        return self.normalize(
            task.reference_text_it
            or task.prompt_it
        )

    def create_shadowing(
        self,
        text,
        source,
        reason,
        topic_id=None,
    ):
        text = text.strip()

        word_count = len(text.split())

        if (
            word_count < 3
            or word_count > self.MAX_WORDS
            or len(text) > 400
        ):
            return None

        return SpeakingSuggestion(
            task=SpokenExerciseTask(
                exercise_type="shadowing",
                prompt_it=(
                    "Ascolta e ripeti la frase."
                ),
                instruction_tr=(
                    "Cümleyi dinle ve doğal "
                    "bir şekilde tekrar et."
                ),
                reference_text_it=text,
                topic_id=topic_id,
            ),
            source=source,
            reason_tr=reason,
        )

    def create_oral_response(
        self,
        question,
        source,
        reason,
        topic_id=None,
    ):
        question = question.strip()

        if not question or len(question) > 500:
            return None

        return SpeakingSuggestion(
            task=SpokenExerciseTask(
                exercise_type="oral_response",
                prompt_it=question,
                instruction_tr=(
                    "İtalyanca ve mümkün olduğunca "
                    "doğal bir şekilde cevap ver."
                ),
                topic_id=topic_id,
            ),
            source=source,
            reason_tr=reason,
        )

    def get_error_suggestions(
        self,
        topics,
        exercise_type,
    ):
        suggestions = []

        records = {}

        for topic in topics:
            occurrences = sorted(
                topic.occurrences,
                key=lambda item: (
                    item.observed_at,
                    item.attempt_id,
                ),
                reverse=True,
            )[:2]

            for occurrence in occurrences:
                if exercise_type == (
                    SpokenExerciseType.ORAL_RESPONSE
                ):
                    expression = (
                        occurrence.natural_alternative
                        or occurrence.corrected
                    )

                    if (
                        not expression.strip()
                        or len(expression) > 150
                    ):
                        continue

                    suggestion = (
                        self.create_oral_response(
                            question=(
                                "Racconta un episodio "
                                "della tua vita usando, "
                                "se possibile, "
                                f"l'espressione «{expression}» "
                                "o una forma adatta al contesto."
                            ),
                            source="conversation_error",
                            reason=(
                                "Önceki konuşmandaki "
                                "bir hatayı pekiştirmek için."
                            ),
                            topic_id=topic.topic_id,
                        )
                    )

                    if suggestion is not None:
                        suggestions.append(suggestion)

                    continue

                record_key = (
                    occurrence.session_id,
                    occurrence.analysis_version,
                )

                if record_key not in records:
                    try:
                        records[record_key] = (
                            self.analyses.get_analysis(
                                occurrence.session_id,
                                version=(
                                    occurrence.analysis_version
                                ),
                            )
                        )

                    except (OSError, ValueError):
                        records[record_key] = None

                record = records[record_key]

                if record is None:
                    continue

                for mistake in record.result.mistakes:
                    if (
                        mistake.topic_id != topic.topic_id
                        or mistake.original != (
                            occurrence.original
                        )
                        or mistake.corrected != (
                            occurrence.corrected
                        )
                        or mistake.possible_transcription_error
                    ):
                        continue

                    for example in mistake.examples_it[:2]:
                        suggestion = (
                            self.create_shadowing(
                                text=example,
                                source="conversation_error",
                                reason=(
                                    "Önceki konuşmandaki "
                                    "bir hatadan seçildi."
                                ),
                                topic_id=topic.topic_id,
                            )
                        )

                        if suggestion is not None:
                            suggestions.append(
                                suggestion
                            )

        return suggestions

    def get_lesson_suggestions(
        self,
        topics,
        exercise_type,
    ):
        suggestions = []

        for topic in topics:
            lesson = self.lessons.get_lesson(
                topic.topic_id
            )

            if lesson is None:
                continue

            if exercise_type == (
                SpokenExerciseType.SHADOWING
            ):
                for example in lesson.content.examples[:3]:
                    suggestion = (
                        self.create_shadowing(
                            text=example.italian,
                            source="lesson",
                            reason=(
                                "Kişisel gramer dersinden "
                                "seçilen bir örnek."
                            ),
                            topic_id=topic.topic_id,
                        )
                    )

                    if suggestion is not None:
                        suggestions.append(suggestion)

            else:
                for question in (
                    lesson.content.speaking_tasks_it[:3]
                ):
                    suggestion = (
                        self.create_oral_response(
                            question=question,
                            source="lesson",
                            reason=(
                                "Kişisel gramer dersine "
                                "yönelik konuşma çalışması."
                            ),
                            topic_id=topic.topic_id,
                        )
                    )

                    if suggestion is not None:
                        suggestions.append(suggestion)

        return suggestions

    def get_vocabulary_suggestions(
        self,
        exercise_type,
    ):
        memory = self.vocabulary.build_memory()

        suggestions = []

        for card in memory.cards[:30]:
            if card.archived:
                continue

            if exercise_type == (
                SpokenExerciseType.SHADOWING
            ):
                for example in card.examples_it[:2]:
                    suggestion = (
                        self.create_shadowing(
                            text=example,
                            source="vocabulary",
                            reason=(
                                f"«{card.expression}» "
                                "kelimesini pekiştirmek için."
                            ),
                        )
                    )

                    if suggestion is not None:
                        suggestions.append(suggestion)

            else:
                suggestion = (
                    self.create_oral_response(
                        question=(
                            "Descrivi una situazione reale "
                            "o immaginaria in cui useresti "
                            f"l'espressione «{card.expression}»."
                        ),
                        source="vocabulary",
                        reason=(
                            "Sözlüğündeki bir ifadeyi "
                            "aktif olarak kullanmak için."
                        ),
                    )
                )

                if suggestion is not None:
                    suggestions.append(suggestion)

        return suggestions

    def build_suggestions(
        self,
        exercise_type,
        limit=8,
    ):
        exercise_type = SpokenExerciseType(
            exercise_type
        )

        if exercise_type not in (
            SpokenExerciseType.SHADOWING,
            SpokenExerciseType.ORAL_RESPONSE,
        ):
            raise ValueError(
                "Unsupported speaking exercise type"
            )

        if not 1 <= limit <= 20:
            raise ValueError(
                "Invalid suggestion limit"
            )

        memory = self.errors.build_memory()

        topics = memory.topics[:self.MAX_TOPICS]

        groups = [
            self.get_error_suggestions(
                topics,
                exercise_type,
            ),
            self.get_lesson_suggestions(
                topics,
                exercise_type,
            ),
            self.get_vocabulary_suggestions(
                exercise_type
            ),
        ]

        attempts = self.storage.list_attempts(
            exercise_type=exercise_type
        )

        practiced = {
            self.task_key(attempt.task)
            for attempt in attempts
        }

        seen = set()

        suggestions = []

        for group in zip_longest(*groups):
            for suggestion in group:
                if suggestion is None:
                    continue

                key = self.task_key(
                    suggestion.task
                )

                if key in seen:
                    continue

                seen.add(key)

                suggestions.append(suggestion)

        suggestions.sort(
            key=lambda suggestion: (
                self.task_key(suggestion.task)
                in practiced
            )
        )

        return suggestions[:limit]


speaking_practice = SpeakingPracticeService()