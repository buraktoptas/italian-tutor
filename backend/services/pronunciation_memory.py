from datetime import datetime, timezone

from ..models.analysis import ErrorCategory
from ..models.pronunciation_memory import (
    PronunciationMemory,
    PronunciationObservation,
    PronunciationPracticeAttempt,
    PronunciationSource,
)
from ..models.spoken_review import (
    SpokenReviewStatus,
)
from .error_memory import error_memory
from .learning_topic_registry import (
    learning_topic_registry,
)
from .spoken_exercise_storage import (
    spoken_exercise_storage,
)
from .spoken_review_service import (
    spoken_review_service,
)


class PronunciationMemoryService:
    MIN_CONFIDENCE = 0.75

    def __init__(
        self,
        errors=None,
        storage=None,
        reviews=None,
        registry=None,
    ):
        self.errors = (
            errors
            if errors is not None
            else error_memory
        )

        self.storage = (
            storage
            if storage is not None
            else spoken_exercise_storage
        )

        self.reviews = (
            reviews
            if reviews is not None
            else spoken_review_service
        )

        self.registry = (
            registry
            if registry is not None
            else learning_topic_registry
        )

    @staticmethod
    def normalize_target_sound(target_sound):
        if target_sound is None:
            return None

        sound = target_sound.strip()

        equivalents = {
            "ʎ": "/ʎ/",
            "[ʎ]": "/ʎ/",
            "/ʎ/": "/ʎ/",

            "ʎː": "/ʎː/",
            "[ʎː]": "/ʎː/",
            "/ʎː/": "/ʎː/",

            "ɲ": "/ɲ/",
            "[ɲ]": "/ɲ/",
            "/ɲ/": "/ɲ/",

            "ɲː": "/ɲː/",
            "[ɲː]": "/ɲː/",
            "/ɲː/": "/ɲː/",

            "ddʒ": "/dʒː/",
            "[ddʒ]": "/dʒː/",
            "/ddʒ/": "/dʒː/",
            "dʒː": "/dʒː/",
            "[dʒː]": "/dʒː/",
            "/dʒː/": "/dʒː/",
        }

        return equivalents.get(
            sound,
            sound,
        )

    def classify_finding(self, finding):
        target_sound = self.normalize_target_sound(
            finding.target_sound
        )

        if finding.topic_id is not None:
            if self.registry.is_pronunciation_topic(
                finding.topic_id
            ):
                return (
                    finding.topic_id,
                    target_sound,
                )
        word = finding.word_it.casefold()

        if (
            "gn" in word
            and target_sound in (
                "/ɲ/",
                "/ɲː/",
            )
        ):
            return (
                "pronunciation_palatal_consonants",
                target_sound,
            )

        if (
            "gg" in word
            and target_sound == "/dʒː/"
        ):
            return (
                "pronunciation_double_consonants",
                target_sound,
            )
        # Compatibility for previously saved
        # palatal consonant findings.
        if "gli" not in finding.word_it.casefold():
            return None, None

        if target_sound in (
            "/ʎ/",
            "/ʎː/",
        ):
            return (
                "pronunciation_palatal_consonants",
                target_sound,
            )

        if target_sound is not None:
            return None, None

        sound_variants = {
            "/ʎː/": (
                "/ʎː/",
                "[ʎː]",
            ),
            "/ʎ/": (
                "/ʎ/",
                "[ʎ]",
            ),
        }

        for sound, variants in sound_variants.items():
            if any(
                variant in finding.issue_tr
                for variant in variants
            ):
                return (
                    "pronunciation_palatal_consonants",
                    sound,
                )

        return None, None

    def extract_conversation_observations(
        self,
        memory,
    ):
        observations = []

        for topic in memory.topics:
            if not self.registry.is_pronunciation_topic(
                topic.topic_id
            ):
                continue

            for occurrence in topic.occurrences:
                if (
                    occurrence.category
                    != ErrorCategory.PRONUNCIATION
                    or occurrence.confidence
                    < self.MIN_CONFIDENCE
                ):
                    continue

                observations.append(
                    PronunciationObservation(
                        source=(
                            PronunciationSource.CONVERSATION
                        ),
                        source_id=(
                            occurrence.attempt_id
                        ),
                        observation_group_id=(
                            f"session:{occurrence.session_id}"
                        ),
                        observed_at=(
                            occurrence.observed_at
                        ),
                        topic_id=(
                            occurrence.topic_id
                        ),
                        word_it=(
                            occurrence.corrected
                            or occurrence.original
                        ),
                        issue_tr=(
                            occurrence.explanation_tr
                        ),
                        confidence=(
                            occurrence.confidence
                        ),
                    )
                )

        return observations

    def extract_exercise_observations(
        self,
        attempt,
        review,
    ):
        result = review.result

        if (
            result.status
            != SpokenReviewStatus.ASSESSED
            or result.confidence
            < self.MIN_CONFIDENCE
        ):
            return []

        if review.batch_id:
            group_id = (
                f"batch:{review.batch_id}"
            )

        else:
            group_id = (
                f"attempt:{attempt.attempt_id}"
            )

        observations = []

        for finding in result.pronunciation_findings:
            if (
                finding.confidence
                < self.MIN_CONFIDENCE
            ):
                continue

            topic_id, target_sound = (
                self.classify_finding(
                    finding
                )
            )

            observations.append(
                PronunciationObservation(
                    source=(
                        PronunciationSource.EXERCISE
                    ),
                    source_id=attempt.attempt_id,
                    observation_group_id=group_id,
                    observed_at=attempt.created_at,
                    topic_id=topic_id,
                    target_sound=target_sound,
                    word_it=finding.word_it,
                    issue_tr=finding.issue_tr,
                    confidence=min(
                        finding.confidence,
                        result.confidence,
                    ),
                )
            )

        return observations

    def build_memory(self):
        error_history = (
            self.errors.build_memory()
        )

        observations = (
            self.extract_conversation_observations(
                error_history
            )
        )

        warnings = list(
            error_history.warnings
        )

        practice_attempts = []

        attempts = self.storage.list_attempts()

        for attempt in attempts:
            try:
                review = self.reviews.get_review(
                    attempt.attempt_id
                )

            except (OSError, ValueError):
                warnings.append(
                    f"Pronunciation review unavailable: "
                    f"{attempt.attempt_id}"
                )

                continue

            if (
                review is not None
                and review.attempt_id
                != attempt.attempt_id
            ):
                warnings.append(
                    f"Pronunciation review mismatch: "
                    f"{attempt.attempt_id}"
                )

                continue

            result = (
                review.result
                if review is not None
                else None
            )

            assessed = (
                result is not None
                and result.status
                == SpokenReviewStatus.ASSESSED
                and result.confidence
                >= self.MIN_CONFIDENCE
            )
            
            if (
                attempt.task.exercise_type
                != "pronunciation"
            ):
                if assessed:
                    observations.extend(
                        self.extract_exercise_observations(
                            attempt,
                            review,
                        )
                    )

                continue

            practice_attempts.append(
                PronunciationPracticeAttempt(
                    attempt_id=attempt.attempt_id,
                    observed_at=attempt.created_at,
                    reference_text_it=(
                        attempt.task.reference_text_it
                    ),
                    status=(
                        "pending"
                        if result is None
                        else (
                            "assessed"
                            if assessed
                            else "insufficient_evidence"
                        )
                    ),
                    batch_id=(
                        review.batch_id
                        if review is not None
                        else None
                    ),
                    score=(
                        result.pronunciation_score
                        if assessed
                        else None
                    ),
                    confidence=(
                        result.confidence
                        if result is not None
                        else None
                    ),
                )
            )

            if assessed:
                observations.extend(
                    self.extract_exercise_observations(
                        attempt,
                        review,
                    )
                )

        unique_observations = {}

        for observation in observations:
            key = (
                observation.source,
                observation.source_id,
                observation.topic_id,
                observation.target_sound,
                observation.word_it.casefold().strip(),
            )

            existing = unique_observations.get(
                key
            )

            if (
                existing is None
                or observation.confidence
                > existing.confidence
            ):
                unique_observations[
                    key
                ] = observation

        return PronunciationMemory(
            generated_at=datetime.now(
                timezone.utc
            ).isoformat(),
            observations=sorted(
                unique_observations.values(),
                key=lambda item: (
                    item.observed_at,
                    item.source_id,
                    item.word_it,
                ),
            ),
            practice_attempts=sorted(
                practice_attempts,
                key=lambda item: (
                    item.observed_at,
                    item.attempt_id,
                ),
            ),
            warnings=list(
                dict.fromkeys(warnings)
            ),
        )

    def get_summary(
        self,
        memory=None,
    ):
        if memory is None:
            memory = self.build_memory()

        topics = {}

        unclassified = []

        for observation in memory.observations:
            if observation.topic_id is None:
                unclassified.append(
                    observation
                )

                continue

            topic = topics.setdefault(
                observation.topic_id,
                [],
            )

            topic.append(
                observation
            )

        topic_summaries = []

        for topic_id, observations in topics.items():
            topic = self.registry.require_topic(
                topic_id
            )

            conversation = [
                item
                for item in observations
                if item.source
                == PronunciationSource.CONVERSATION
            ]

            exercises = [
                item
                for item in observations
                if item.source
                == PronunciationSource.EXERCISE
            ]

            conversation_groups = {
                item.observation_group_id
                for item in conversation
            }

            exercise_groups = {
                item.observation_group_id
                for item in exercises
            }

            topic_summaries.append(
                {
                    "topic_id": topic_id,
                    "topic_name": topic.name_it,
                    "conversation_findings": len(
                        conversation
                    ),
                    "conversation_sessions": len(
                        conversation_groups
                    ),
                    "exercise_findings": len(
                        exercises
                    ),
                    "exercise_review_groups": len(
                        exercise_groups
                    ),
                    "words": sorted({
                        item.word_it
                        for item in observations
                    }),
                    "target_sounds": sorted({
                        item.target_sound
                        for item in observations
                        if item.target_sound
                    }),
                }
            )

        return {
            "practice_attempt_count": len(
                memory.practice_attempts
            ),
            "assessed_practice_count": sum(
                item.status == "assessed"
                for item in memory.practice_attempts
            ),
            "pending_practice_count": sum(
                item.status == "pending"
                for item in memory.practice_attempts
            ),
            "insufficient_evidence_count": sum(
                item.status == "insufficient_evidence"
                for item in memory.practice_attempts
            ),
            "finding_count": len(
                memory.observations
            ),
            "unclassified_finding_count": len(
                unclassified
            ),
            "topics": sorted(
                topic_summaries,
                key=lambda item: (
                    -item["conversation_sessions"],
                    -item["exercise_review_groups"],
                    item["topic_id"],
                ),
            ),
            "warnings": memory.warnings,
        }


pronunciation_memory = PronunciationMemoryService()