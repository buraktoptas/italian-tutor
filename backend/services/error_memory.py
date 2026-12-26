from datetime import datetime, timezone

from ..models.error_memory import (
    ErrorMemory,
    ErrorOccurrence,
    TopicErrorHistory,
)
from ..models.learning_attempt import (
    AttemptOutcome,
    ObservationSource,
)
from .analysis_storage import analysis_storage
from .learner_profile import learner_profile


class ErrorMemoryService:
    def __init__(
        self,
        analyses=None,
        profiles=None,
    ):
        self.analyses = (
            analyses
            if analyses is not None
            else analysis_storage
        )

        self.profiles = (
            profiles
            if profiles is not None
            else learner_profile
        )

    def extract_occurrences(
        self,
        record,
        session,
        warnings,
    ):
        learning_data = record.learning_data

        if (
            learning_data is None
            or learning_data.version != "1.1"
        ):
            warnings.append(
                f"Compatible learning data unavailable: "
                f"{session.session_id}"
            )

            return []

        corrections = {
            correction.mistake_attempt_id: correction
            for correction in learning_data.corrections
        }

        occurrences = []

        for attempt in learning_data.attempts:
            if attempt.outcome != AttemptOutcome.INCORRECT:
                continue

            if attempt.source != ObservationSource.MISTAKE:
                continue

            if attempt.source_index >= len(
                record.result.mistakes
            ):
                warnings.append(
                    f"Invalid mistake index: "
                    f"{attempt.attempt_id}"
                )

                continue

            mistake = record.result.mistakes[
                attempt.source_index
            ]

            if mistake.topic_id != attempt.topic_id:
                warnings.append(
                    f"Mistake topic mismatch: "
                    f"{attempt.attempt_id}"
                )

                continue

            if mistake.possible_transcription_error:
                warnings.append(
                    f"Possible transcription error: "
                    f"{attempt.attempt_id}"
                )

                continue

            correction = corrections.get(
                attempt.attempt_id
            )

            occurrences.append(
                ErrorOccurrence(
                    attempt_id=attempt.attempt_id,
                    session_id=session.session_id,
                    analysis_version=(
                        session.analysis_version
                    ),
                    observed_at=session.started_at,
                    message_id=attempt.message_id,
                    topic_id=attempt.topic_id,
                    topic_name=attempt.topic_name,
                    category=mistake.category,
                    severity=mistake.severity,
                    original=mistake.original,
                    corrected=mistake.corrected,
                    natural_alternative=(
                        mistake.natural_alternative
                    ),
                    explanation_tr=(
                        mistake.explanation_tr
                    ),
                    evidence_quote=mistake.evidence.quote,
                    confidence=attempt.confidence,
                    transcript_start=(
                        attempt.transcript_start
                    ),
                    transcript_end=(
                        attempt.transcript_end
                    ),
                    audio_start_seconds=(
                        mistake.evidence.audio_start_seconds
                    ),
                    audio_end_seconds=(
                        mistake.evidence.audio_end_seconds
                    ),
                    correction_kind=(
                        correction.kind
                        if correction is not None
                        else None
                    ),
                    correction_expression=(
                        correction.expression
                        if correction is not None
                        else None
                    ),
                )
            )

        return occurrences

    def build_memory(self, profile=None):
        if profile is None:
            profile = self.profiles.build_profile()

        topics = {}
        warnings = list(profile.warnings)

        seen_occurrences = set()

        for session in profile.sessions:
            try:
                record = self.analyses.get_analysis(
                    session.session_id,
                    version=session.analysis_version,
                )

            except (OSError, ValueError):
                warnings.append(
                    f"Analysis unavailable: "
                    f"{session.session_id}"
                )

                continue

            if (
                record is None
                or record.session_id != session.session_id
            ):
                warnings.append(
                    f"Invalid analysis record: "
                    f"{session.session_id}"
                )

                continue

            occurrences = self.extract_occurrences(
                record,
                session,
                warnings,
            )

            for occurrence in occurrences:
                occurrence_key = (
                    occurrence.session_id,
                    occurrence.attempt_id,
                )

                if occurrence_key in seen_occurrences:
                    continue

                seen_occurrences.add(occurrence_key)

                topic = topics.get(
                    occurrence.topic_id
                )

                if topic is None:
                    topic = TopicErrorHistory(
                        topic_id=occurrence.topic_id,
                        topic_name=occurrence.topic_name,
                    )

                    topics[occurrence.topic_id] = topic

                topic.occurrences.append(occurrence)

        for topic in topics.values():
            topic.occurrences.sort(
                key=lambda occurrence: (
                    occurrence.observed_at,
                    occurrence.session_id,
                    occurrence.transcript_start
                    if occurrence.transcript_start is not None
                    else -1,
                    occurrence.attempt_id,
                )
            )

        return ErrorMemory(
            generated_at=datetime.now(
                timezone.utc
            ).isoformat(),
            topics=sorted(
                topics.values(),
                key=lambda topic: (
                    -topic.error_sessions,
                    -topic.total_errors,
                    topic.topic_id,
                ),
            ),
            warnings=list(dict.fromkeys(warnings)),
        )

    def get_summary(self, memory=None):
        if memory is None:
            memory = self.build_memory()

        return {
            "total_errors": memory.total_errors,
            "observed_topic_count": (
                memory.observed_topic_count
            ),
            "recurring_topic_count": (
                memory.recurring_topic_count
            ),
            "self_corrections": sum(
                topic.self_corrections
                for topic in memory.topics
            ),
            "assisted_corrections": sum(
                topic.assisted_corrections
                for topic in memory.topics
            ),
            "topics": [
                {
                    "topic_id": topic.topic_id,
                    "topic_name": topic.topic_name,
                    "total_errors": topic.total_errors,
                    "error_sessions": topic.error_sessions,
                    "is_recurring": topic.is_recurring,
                    "first_observed_at": (
                        topic.first_observed_at
                    ),
                    "last_observed_at": (
                        topic.last_observed_at
                    ),
                    "self_corrections": (
                        topic.self_corrections
                    ),
                    "assisted_corrections": (
                        topic.assisted_corrections
                    ),
                }
                for topic in memory.topics
            ],
            "warnings": memory.warnings,
        }


error_memory = ErrorMemoryService()