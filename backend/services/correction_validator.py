from collections import Counter

from ..models.analysis import (
    CorrectionKind,
    EvidenceSource,
)

from ..models.learning_attempt import (
    AttemptOutcome,
    ObservationSource,
    VerifiedCorrection,
)

from .evidence_locator import (
    evidence_locator,
    LocationStatus,
)


class CorrectionValidator:
    MIN_CONFIDENCE = 0.75

    @staticmethod
    def normalize_expression(expression):
        return " ".join(
            expression.casefold()
            .replace("’", "'")
            .split()
        )

    def locate(
        self,
        evidence,
        expression,
        messages,
        speaker,
    ):
        if evidence.source != EvidenceSource.TRANSCRIPT:
            return None

        if (
            evidence.audio_start_seconds is not None
            or evidence.audio_end_seconds is not None
        ):
            return None

        if evidence.confidence < self.MIN_CONFIDENCE:
            return None

        message = messages.get(
            evidence.message_id
        )

        if (
            message is None
            or message["speaker"] != speaker
        ):
            return None

        result = evidence_locator.locate(
            text=message["text"],
            quote=evidence.quote,
            expression=expression,
            quote_start=evidence.quote_start,
            expression_start=evidence.expression_start,
        )

        if result.status != LocationStatus.UNIQUE:
            return None

        return result.location

    def validate_candidate(
        self,
        attempt,
        mistake,
        correction,
        messages,
        message_positions,
    ):
        if (
            attempt.transcript_start is None
            or attempt.transcript_end is None
        ):
            return None

        if attempt.confidence < self.MIN_CONFIDENCE:
            return None

        original = self.normalize_expression(
            mistake.original
        )

        corrected = self.normalize_expression(
            mistake.corrected
        )

        observed = self.normalize_expression(
            correction.expression
        )

        if (
            observed == original
            or observed != corrected
        ):
            return None

        location = self.locate(
            evidence=correction.evidence,
            expression=correction.expression,
            messages=messages,
            speaker="user",
        )

        if location is None:
            return None

        correction_message_id = (
            correction.evidence.message_id
        )

        confidence = min(
            attempt.confidence,
            correction.evidence.confidence,
        )

        tutor_message_id = None

        if correction.kind == CorrectionKind.SELF:
            if correction.tutor_evidence is not None:
                return None

            if correction_message_id != attempt.message_id:
                return None

            if (
                location.expression_start
                < attempt.transcript_end
            ):
                return None

        elif correction.kind == CorrectionKind.TUTOR_ASSISTED:
            tutor_evidence = correction.tutor_evidence

            if tutor_evidence is None:
                return None

            tutor_location = self.locate(
                evidence=tutor_evidence,
                expression=correction.expression,
                messages=messages,
                speaker="assistant",
            )

            if tutor_location is None:
                return None

            tutor_message_id = tutor_evidence.message_id

            mistake_position = message_positions.get(
                attempt.message_id
            )

            tutor_position = message_positions.get(
                tutor_message_id
            )

            correction_position = message_positions.get(
                correction_message_id
            )

            if None in (
                mistake_position,
                tutor_position,
                correction_position,
            ):
                return None

            if (
                tutor_position != mistake_position + 1
                or correction_position != tutor_position + 1
            ):
                return None

            confidence = min(
                confidence,
                tutor_evidence.confidence,
            )

        else:
            return None

        return VerifiedCorrection(
            mistake_attempt_id=attempt.attempt_id,
            topic_id=attempt.topic_id,
            kind=correction.kind,
            expression=correction.expression,
            message_id=correction_message_id,
            transcript_start=location.expression_start,
            transcript_end=location.expression_end,
            tutor_message_id=tutor_message_id,
            confidence=confidence,
        )

    @staticmethod
    def get_correction_key(correction):
        return (
            correction.topic_id,
            correction.message_id,
            correction.transcript_start,
            correction.transcript_end,
        )

    def validate(
        self,
        result,
        attempts,
        messages,
    ):
        if messages is None:
            return [], []

        messages_by_id = {
            message["message_id"]: message
            for message in messages
        }

        message_positions = {
            message["message_id"]: index
            for index, message in enumerate(messages)
        }

        candidates = []
        warnings = []

        for attempt in attempts:
            if (
                attempt.outcome
                != AttemptOutcome.INCORRECT
                or attempt.source
                != ObservationSource.MISTAKE
            ):
                continue

            if attempt.source_index >= len(
                result.mistakes
            ):
                continue

            mistake = result.mistakes[
                attempt.source_index
            ]

            correction = getattr(
                mistake,
                "observed_correction",
                None,
            )

            if correction is None:
                continue

            candidate = self.validate_candidate(
                attempt=attempt,
                mistake=mistake,
                correction=correction,
                messages=messages_by_id,
                message_positions=message_positions,
            )

            if candidate is None:
                warnings.append(
                    f"Unverified correction: "
                    f"{attempt.attempt_id}"
                )
                continue

            candidates.append(candidate)

        counts = Counter(
            self.get_correction_key(candidate)
            for candidate in candidates
        )

        corrections = []

        for candidate in candidates:
            key = self.get_correction_key(
                candidate
            )

            if counts[key] > 1:
                warnings.append(
                    f"Conflicting correction claims: "
                    f"{candidate.mistake_attempt_id}"
                )
                continue

            corrections.append(candidate)

        return corrections, warnings

    def remove_duplicate_correct_usages(
        self,
        attempts,
        corrections,
    ):
        correction_keys = {
            self.get_correction_key(correction)
            for correction in corrections
        }

        return [
            attempt
            for attempt in attempts
            if not (
                attempt.outcome == AttemptOutcome.CORRECT
                and (
                    attempt.topic_id,
                    attempt.message_id,
                    attempt.transcript_start,
                    attempt.transcript_end,
                ) in correction_keys
            )
        ]


correction_validator = CorrectionValidator()