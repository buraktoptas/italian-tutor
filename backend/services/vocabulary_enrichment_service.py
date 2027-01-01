from .analysis_retry import AnalysisRetry
from .analysis_runner import analysis_lock

from .conversation_analyzer import (
    AnalysisValidationError,
)

from .vocabulary_enricher import (
    VocabularyEnricher,
)

from .vocabulary_memory import (
    vocabulary_memory,
)


class VocabularyEnrichmentInputError(ValueError):
    pass


class VocabularyEnrichmentBusyError(RuntimeError):
    pass


class VocabularyEnrichmentService:
    def __init__(
        self,
        memory=None,
        retry_factory=None,
        lock=None,
    ):
        self.memory = (
            memory
            if memory is not None
            else vocabulary_memory
        )

        self.retry_factory = (
            retry_factory
            if retry_factory is not None
            else AnalysisRetry
        )

        self.lock = (
            lock
            if lock is not None
            else analysis_lock
        )

    def get_existing(self, expression):
        card_id = self.memory.create_card_id(
            expression
        )

        memory = self.memory.build_memory(
            include_archived=True
        )

        return memory.get_card(card_id)

    def enrich(self, expression):
        expression = " ".join(
            expression.split()
        )

        if not expression:
            raise VocabularyEnrichmentInputError(
                "Vocabulary expression cannot be empty"
            )

        if len(expression) > 300:
            raise VocabularyEnrichmentInputError(
                "Vocabulary expression is too long"
            )

        existing = self.get_existing(
            expression
        )

        if existing is not None:
            return existing, False

        if not self.lock.acquire(
            blocking=False
        ):
            raise VocabularyEnrichmentBusyError(
                "Another AI operation is running"
            )

        retry = None

        try:
            existing = self.get_existing(
                expression
            )

            if existing is not None:
                return existing, False

            retry = self.retry_factory(
                analyzer_factory=lambda model: (
                    VocabularyEnricher(
                        expression=expression,
                        model=model,
                    )
                )
            )

            record = retry.analyze(
                expression
            )

            if self.memory.normalize_expression(
                record.expression
            ) != self.memory.normalize_expression(
                expression
            ):
                raise AnalysisValidationError(
                    "Vocabulary expression mismatch"
                )

            if not record.content.valid_expression:
                raise VocabularyEnrichmentInputError(
                    record.content.feedback_tr
                )

            try:
                card = self.memory.add_card(
                    expression=expression,
                    meanings_tr=None,
                    enrichment=record,
                )

            except ValueError as error:
                if str(error) != (
                    "Vocabulary card already exists"
                ):
                    raise

                existing = self.get_existing(
                    expression
                )

                if existing is None:
                    raise

                return existing, False

            return card, True

        finally:
            try:
                if retry is not None:
                    retry.close()

            finally:
                self.lock.release()


vocabulary_enrichment_service = (
    VocabularyEnrichmentService()
)