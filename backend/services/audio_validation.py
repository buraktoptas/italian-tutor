from math import isfinite

from ..models.analysis import (
    EvidenceSource,
    ErrorCategory,
    Severity,
)


class AudioValidationError(ValueError):
    pass


class AudioValidator:
    MIN_PRONUNCIATION_CONFIDENCE = 0.75

    def is_pronunciation_topic(self, topic_id):
        return topic_id.startswith("pronunciation_")

    def validate_evidence(
        self,
        evidence,
        user_messages,
        duration_seconds,
    ):
        if not evidence.quote.strip():
            raise AudioValidationError(
                "Evidence quote is empty"
            )

        if (
            not isfinite(evidence.confidence)
            or not 0 <= evidence.confidence <= 1
        ):
            raise AudioValidationError(
                "Invalid evidence confidence"
            )

        if evidence.message_id is not None:
            if evidence.message_id not in user_messages:
                raise AudioValidationError(
                    "Invalid student message ID"
                )

        if evidence.source in (
            EvidenceSource.TRANSCRIPT,
            EvidenceSource.BOTH,
        ):
            if evidence.message_id is None:
                raise AudioValidationError(
                    "Transcript evidence requires a message ID"
                )

            message = user_messages[evidence.message_id]

            if evidence.quote not in message["text"]:
                raise AudioValidationError(
                    "Evidence quote not found in transcript"
                )

        start = evidence.audio_start_seconds
        end = evidence.audio_end_seconds

        if start is None and end is None:
            return

        if evidence.source == EvidenceSource.TRANSCRIPT:
            raise AudioValidationError(
                "Transcript evidence cannot have audio timestamps"
            )

        if start is None or end is None:
            raise AudioValidationError(
                "Incomplete audio timestamps"
            )

        if (
            not isfinite(start)
            or not isfinite(end)
            or start < 0
            or end <= start
        ):
            raise AudioValidationError(
                "Invalid audio timestamps"
            )

        if end > duration_seconds:
            raise AudioValidationError(
                "Audio timestamp exceeds recording duration"
            )

    def validate_pronunciation_evidence(self, evidence):
        if evidence.source not in (
            EvidenceSource.AUDIO,
            EvidenceSource.BOTH,
        ):
            raise AudioValidationError(
                "Pronunciation requires audio evidence"
            )

        if (
            evidence.confidence
            < self.MIN_PRONUNCIATION_CONFIDENCE
        ):
            raise AudioValidationError(
                "Pronunciation confidence is too low"
            )

    def validate_mistake(
        self,
        mistake,
        user_messages,
        duration_seconds,
    ):
        self.validate_evidence(
            mistake.evidence,
            user_messages,
            duration_seconds,
        )

        if (
            mistake.category == ErrorCategory.PRONUNCIATION
            or self.is_pronunciation_topic(mistake.topic_id)
        ):
            self.validate_pronunciation_evidence(
                mistake.evidence
            )

        if (
            not mistake.original.strip()
            or mistake.original not in mistake.evidence.quote
        ):
            raise AudioValidationError(
                "Original expression not found in evidence"
            )

    def validate_correct_usage(
        self,
        correct_usage,
        user_messages,
        duration_seconds,
    ):
        self.validate_evidence(
            correct_usage.evidence,
            user_messages,
            duration_seconds,
        )

        if self.is_pronunciation_topic(
            correct_usage.topic_id
        ):
            self.validate_pronunciation_evidence(
                correct_usage.evidence
            )

        if (
            not correct_usage.expression.strip()
            or correct_usage.expression
            not in correct_usage.evidence.quote
        ):
            raise AudioValidationError(
                "Correct expression not found in evidence"
            )

    def validate_pronunciation_assessment(
        self,
        pronunciation,
    ):
        if (
            not isfinite(pronunciation.confidence)
            or not 0 <= pronunciation.confidence <= 1
        ):
            raise AudioValidationError(
                "Invalid pronunciation confidence"
            )

        if pronunciation.score is None:
            if pronunciation.estimated_level is not None:
                raise AudioValidationError(
                    "Pronunciation level requires a score"
                )

            if pronunciation.confidence != 0:
                raise AudioValidationError(
                    "Unavailable pronunciation requires zero confidence"
                )

        else:
            if (
                not isfinite(pronunciation.score)
                or not 0 <= pronunciation.score <= 100
            ):
                raise AudioValidationError(
                    "Invalid pronunciation score"
                )

            if pronunciation.confidence <= 0:
                raise AudioValidationError(
                    "Pronunciation score requires positive confidence"
                )

    def get_confirmed_pronunciation_topics(self, result):
        return {
            mistake.topic_id
            for mistake in result.mistakes
            if mistake.category == ErrorCategory.PRONUNCIATION
            and self.is_pronunciation_topic(mistake.topic_id)
            and mistake.severity != Severity.SUGGESTION
            and not mistake.possible_transcription_error
            and mistake.evidence.confidence
            >= self.MIN_PRONUNCIATION_CONFIDENCE
        }

    def validate_pronunciation_priorities(self, result):
        confirmed_topics = (
            self.get_confirmed_pronunciation_topics(result)
        )

        for priority in result.learning_priorities:
            if (
                self.is_pronunciation_topic(priority.topic_id)
                and priority.topic_id not in confirmed_topics
            ):
                raise AudioValidationError(
                    "Pronunciation priority requires a confirmed mistake"
                )

    def validate_pronunciation_topic_assessments(self, result):
        confirmed_topics = (
            self.get_confirmed_pronunciation_topics(result)
        )

        correct_topics = {
            usage.topic_id
            for usage in result.correct_usages
            if self.is_pronunciation_topic(usage.topic_id)
        }

        for topic in result.topic_assessments:
            if not self.is_pronunciation_topic(topic.topic_id):
                continue

            if (
                topic.incorrect_uses > 0
                and topic.topic_id not in confirmed_topics
            ):
                raise AudioValidationError(
                    "Incorrect pronunciation uses require evidence"
                )

            if (
                topic.correct_uses > 0
                and topic.topic_id not in correct_topics
            ):
                raise AudioValidationError(
                    "Correct pronunciation uses require evidence"
                )

    def apply_local_metrics(
        self,
        result,
        speech_activity,
    ):
        metrics = result.assessment.fluency_metrics

        metrics.user_speaking_seconds = (
            speech_activity.get("detected_speech_seconds")
        )

        metrics.words_per_minute = (
            speech_activity.get("words_per_minute")
        )

        return result

    def validate(
        self,
        result,
        messages,
        duration_seconds,
        speech_activity,
    ):
        if (
            not isfinite(duration_seconds)
            or duration_seconds <= 0
        ):
            raise AudioValidationError(
                "Invalid audio recording duration"
            )

        user_messages = {
            message["message_id"]: message
            for message in messages
            if message["speaker"] == "user"
            and message["text"].strip()
        }

        for mistake in result.mistakes:
            self.validate_mistake(
                mistake,
                user_messages,
                duration_seconds,
            )

        for correct_usage in result.correct_usages:
            self.validate_correct_usage(
                correct_usage,
                user_messages,
                duration_seconds,
            )

        self.validate_pronunciation_assessment(
            result.assessment.pronunciation
        )

        self.validate_pronunciation_priorities(result)

        self.validate_pronunciation_topic_assessments(
            result
        )

        return self.apply_local_metrics(
            result,
            speech_activity,
        )


audio_validator = AudioValidator()