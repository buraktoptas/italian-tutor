from collections import defaultdict
from hashlib import sha256
from math import isfinite
import json

from ..models.analysis import (
    Severity,
    EvidenceSource,
    CorrectionKind,
)

from ..models.learning_attempt import (
    AttemptOutcome,
    ObservationSource,
    LearningAttempt,
    LearningTopicStatistics,
    LearningData,
)

from .learning_topic_registry import (
    learning_topic_registry,
)

from .evidence_locator import (
    evidence_locator,
    LocationStatus,
)

from .correction_validator import (
    correction_validator,
)


class LearningDataValidator:
    MIN_CONFIDENCE = 0.75

    def __init__(self, registry=None):
        self.registry = (
            registry
            if registry is not None
            else learning_topic_registry
        )

    def normalize_expression(self, expression):
        return " ".join(
            expression.casefold()
            .replace("’", "'")
            .split()
        )

    def get_attempt_key(
        self,
        topic_id,
        expression,
        evidence,
        location=None,
    ):
        if location is not None:
            position = (
                "transcript",
                evidence.message_id,
                location.expression_start,
                location.expression_end,
            )

        else:
            position = (
                evidence.message_id,
                evidence.audio_start_seconds,
                evidence.audio_end_seconds,
            )

        return (
            topic_id,
            position,
            self.normalize_expression(expression),
        )

    def locate_observation(
        self,
        item,
        expression,
        user_messages,
    ):
        evidence = item.evidence

        if evidence.source == EvidenceSource.AUDIO:
            if (
                evidence.message_id is not None
                and evidence.message_id not in user_messages
            ):
                return None, "evidence_invalid_message"

            start = evidence.audio_start_seconds
            end = evidence.audio_end_seconds

            if (
                start is None
                or end is None
                or not isfinite(start)
                or not isfinite(end)
                or start < 0
                or end <= start
            ):
                return None, "evidence_invalid_audio_range"

            if (
                not expression.strip()
                or expression not in evidence.quote
            ):
                return None, "evidence_expression_not_found"

            return None, None

        message = user_messages.get(
            evidence.message_id
        )

        if message is None:
            return None, "evidence_invalid_message"

        result = evidence_locator.locate(
            text=message["text"],
            quote=evidence.quote,
            expression=expression,
            quote_start=evidence.quote_start,
            expression_start=evidence.expression_start,
        )

        if result.status == LocationStatus.NOT_FOUND:
            return None, "evidence_expression_not_found"

        if result.status == LocationStatus.AMBIGUOUS:
            return None, "evidence_ambiguous_location"

        return result.location, None

    def create_attempt_id(self, session_id, key):
        content = json.dumps(
            [session_id, key],
            ensure_ascii=False,
        )

        return sha256(
            content.encode("utf-8")
        ).hexdigest()

    def classify_mistake(self, mistake):
        if not self.registry.exists(
            mistake.topic_id
        ):
            return (
                AttemptOutcome.UNVERIFIED,
                "unknown_topic",
            )

        if not self.registry.is_category_allowed(
            mistake.topic_id,
            mistake.category,
        ):
            return (
                AttemptOutcome.UNVERIFIED,
                "incompatible_category",
            )

        if mistake.possible_transcription_error:
            return (
                AttemptOutcome.UNCERTAIN,
                "possible_transcription_error",
            )

        if mistake.evidence.confidence < self.MIN_CONFIDENCE:
            return (
                AttemptOutcome.UNCERTAIN,
                "low_confidence",
            )

        if mistake.severity == Severity.SUGGESTION:
            return (
                AttemptOutcome.SUGGESTION,
                "stylistic_suggestion",
            )

        return AttemptOutcome.INCORRECT, None

    def classify_correct_usage(self, usage):
        if not self.registry.exists(
            usage.topic_id
        ):
            return (
                AttemptOutcome.UNVERIFIED,
                "unknown_topic",
            )

        if usage.evidence.confidence < self.MIN_CONFIDENCE:
            return (
                AttemptOutcome.UNCERTAIN,
                "low_confidence",
            )

        return AttemptOutcome.CORRECT, None

    def create_attempt(
        self,
        session_id,
        item,
        expression,
        outcome,
        reason,
        source,
        source_index,
        user_messages=None,
    ):
        location = None

        if user_messages is not None:
            location, location_error = (
                self.locate_observation(
                    item,
                    expression,
                    user_messages,
                )
            )

            if location_error is not None:
                outcome = AttemptOutcome.UNVERIFIED
                reason = location_error

        key = self.get_attempt_key(
            item.topic_id,
            expression,
            item.evidence,
            location=location,
        )

        topic = self.registry.get_topic(
            item.topic_id
        )

        attempt = LearningAttempt(
            attempt_id=self.create_attempt_id(
                session_id,
                key,
            ),
            topic_id=item.topic_id,
            topic_name=(
                topic.name_it
                if topic is not None
                else item.topic_name
            ),
            message_id=item.evidence.message_id,
            expression=expression,
            transcript_start=(
                location.expression_start
                if location is not None
                else None
            ),
            transcript_end=(
                location.expression_end
                if location is not None
                else None
            ),
            outcome=outcome,
            confidence=item.evidence.confidence,
            source=source,
            source_index=source_index,
            reason=reason,
        )

        return key, attempt

    def collect_attempts(
        self,
        session_id,
        result,
        messages=None,
    ):
        grouped = defaultdict(list)

        user_messages = (
            {
                message["message_id"]: message
                for message in messages
                if message["speaker"] == "user"
                and message["text"].strip()
            }
            if messages is not None
            else None
        )

        for index, mistake in enumerate(
            result.mistakes
        ):
            outcome, reason = self.classify_mistake(
                mistake
            )

            key, attempt = self.create_attempt(
                session_id=session_id,
                item=mistake,
                expression=mistake.original,
                outcome=outcome,
                reason=reason,
                source=ObservationSource.MISTAKE,
                source_index=index,
                user_messages=user_messages,
            )

            grouped[key].append(attempt)

        for index, usage in enumerate(
            result.correct_usages
        ):
            outcome, reason = (
                self.classify_correct_usage(usage)
            )

            key, attempt = self.create_attempt(
                session_id=session_id,
                item=usage,
                expression=usage.expression,
                outcome=outcome,
                reason=reason,
                source=ObservationSource.CORRECT_USAGE,
                source_index=index,
                user_messages=user_messages,
            )

            grouped[key].append(attempt)

        return grouped

    def resolve_duplicates(self, attempts):
        if len(attempts) == 1:
            return attempts[0], None

        outcomes = {
            attempt.outcome
            for attempt in attempts
        }

        strongest = max(
            attempts,
            key=lambda attempt: attempt.confidence,
        )

        if (
            AttemptOutcome.CORRECT in outcomes
            and AttemptOutcome.INCORRECT in outcomes
        ):
            return (
                strongest.model_copy(
                    update={
                        "outcome": AttemptOutcome.UNCERTAIN,
                        "reason": "conflicting_observations",
                    }
                ),
                "conflicting_observations",
            )

        if AttemptOutcome.UNVERIFIED in outcomes:
            return (
                strongest.model_copy(
                    update={
                        "outcome": AttemptOutcome.UNVERIFIED,
                        "reason": "unverified_duplicate",
                    }
                ),
                "unverified_duplicate",
            )

        if AttemptOutcome.UNCERTAIN in outcomes:
            return (
                strongest.model_copy(
                    update={
                        "outcome": AttemptOutcome.UNCERTAIN,
                        "reason": "uncertain_duplicate",
                    }
                ),
                "uncertain_duplicate",
            )

        if (
            AttemptOutcome.SUGGESTION in outcomes
            and AttemptOutcome.INCORRECT in outcomes
        ):
            return (
                strongest.model_copy(
                    update={
                        "outcome": AttemptOutcome.UNCERTAIN,
                        "reason": "conflicting_classification",
                    }
                ),
                "conflicting_classification",
            )

        if AttemptOutcome.CORRECT in outcomes:
            strongest = max(
                (
                    attempt
                    for attempt in attempts
                    if attempt.outcome
                    == AttemptOutcome.CORRECT
                ),
                key=lambda attempt: attempt.confidence,
            )

        return strongest, "duplicate_observation"

    def build_attempts(
        self,
        session_id,
        result,
        messages=None,
    ):
        grouped = self.collect_attempts(
            session_id,
            result,
            messages=messages,
        )

        attempts = []
        warnings = []

        for group in grouped.values():
            attempt, warning = (
                self.resolve_duplicates(group)
            )

            attempts.append(attempt)

            if warning is not None:
                warnings.append(
                    f"{warning}: "
                    f"{attempt.topic_id} / "
                    f"{attempt.expression}"
                )

            for observation in group:
                if (
                    observation.reason
                    and observation.reason.startswith(
                        "evidence_"
                    )
                ):
                    warnings.append(
                        f"{observation.reason}: "
                        f"{observation.topic_id} / "
                        f"{observation.expression}"
                    )

        return attempts, warnings

    def build_statistics(self, attempts):
        statistics = {}

        outcome_fields = {
            AttemptOutcome.CORRECT: "correct_uses",
            AttemptOutcome.INCORRECT: "incorrect_uses",
            AttemptOutcome.UNCERTAIN: "uncertain_uses",
            AttemptOutcome.SUGGESTION: "suggestions",
            AttemptOutcome.UNVERIFIED: "unverified_uses",
        }

        for attempt in attempts:
            if not self.registry.exists(
                attempt.topic_id
            ):
                continue

            if attempt.topic_id not in statistics:
                statistics[attempt.topic_id] = (
                    LearningTopicStatistics(
                        topic_id=attempt.topic_id,
                        topic_name=attempt.topic_name,
                    )
                )

            topic = statistics[attempt.topic_id]

            field = outcome_fields[
                attempt.outcome
            ]

            setattr(
                topic,
                field,
                getattr(topic, field) + 1,
            )

        return sorted(
            statistics.values(),
            key=lambda topic: topic.topic_id,
        )

    def compare_statistics(
        self,
        reported_assessments,
        statistics,
    ):
        warnings = []

        calculated = {
            topic.topic_id: topic
            for topic in statistics
        }

        reported_ids = set()

        for reported in reported_assessments:
            if reported.topic_id in reported_ids:
                warnings.append(
                    f"Duplicate reported assessment: "
                    f"{reported.topic_id}"
                )
                continue

            reported_ids.add(reported.topic_id)

            topic = calculated.get(
                reported.topic_id
            )

            if topic is None:
                if reported.opportunities > 0:
                    warnings.append(
                        f"No supporting observations: "
                        f"{reported.topic_id}"
                    )
                continue

            reported_counts = (
                reported.opportunities,
                reported.correct_uses,
                reported.incorrect_uses,
                reported.uncertain_uses,
            )

            calculated_counts = (
                topic.opportunities,
                topic.correct_uses,
                topic.incorrect_uses,
                topic.uncertain_uses,
            )

            if reported_counts != calculated_counts:
                warnings.append(
                    f"Topic count mismatch: "
                    f"{reported.topic_id}; "
                    f"reported={reported_counts}; "
                    f"calculated={calculated_counts}"
                )

        for topic in statistics:
            if (
                topic.opportunities > 0
                and topic.topic_id not in reported_ids
            ):
                warnings.append(
                    f"Missing reported assessment: "
                    f"{topic.topic_id}"
                )

        return warnings

    def validate_priorities(
        self,
        priorities,
        statistics,
    ):
        calculated = {
            topic.topic_id: topic
            for topic in statistics
        }

        eligible = []
        warnings = []

        for priority in sorted(
            priorities,
            key=lambda item: item.priority,
        ):
            topic_id = priority.topic_id

            if topic_id in eligible:
                warnings.append(
                    f"Duplicate learning priority: "
                    f"{topic_id}"
                )
                continue

            topic = calculated.get(topic_id)

            if (
                topic is None
                or topic.incorrect_uses == 0
            ):
                warnings.append(
                    f"Unsupported learning priority: "
                    f"{topic_id}"
                )
                continue

            eligible.append(topic_id)

        return eligible, warnings

    def validate(
        self,
        session_id,
        result,
        messages=None,
    ):
        attempts, warnings = self.build_attempts(
            session_id,
            result,
            messages=messages,
        )

        corrections, correction_warnings = (
            correction_validator.validate(
                result=result,
                attempts=attempts,
                messages=messages,
            )
        )

        warnings.extend(correction_warnings)

        attempts = (
            correction_validator
            .remove_duplicate_correct_usages(
                attempts,
                corrections,
            )
        )

        statistics = self.build_statistics(
            attempts
        )

        topics = {
            topic.topic_id: topic
            for topic in statistics
        }

        for correction in corrections:
            topic = topics.get(
                correction.topic_id
            )

            if topic is None:
                continue

            if correction.kind == CorrectionKind.SELF:
                topic.self_corrections += 1

            elif correction.kind == CorrectionKind.TUTOR_ASSISTED:
                topic.assisted_corrections += 1

        warnings.extend(
            self.compare_statistics(
                result.topic_assessments,
                statistics,
            )
        )

        eligible, priority_warnings = (
            self.validate_priorities(
                result.learning_priorities,
                statistics,
            )
        )

        warnings.extend(priority_warnings)

        return LearningData(
            version=(
                "1.1"
                if messages is not None
                else "1.0"
            ),
            attempts=attempts,
            corrections=corrections,
            topic_statistics=statistics,
            eligible_priority_topic_ids=eligible,
            warnings=list(dict.fromkeys(warnings)),
        )


learning_data_validator = LearningDataValidator()