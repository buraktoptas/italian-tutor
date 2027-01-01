from pydantic import BaseModel, Field, field_validator

from .analysis import VocabularySuggestion
from .vocabulary_enrichment import (
    VocabularyEnrichmentRecord,
)

class VocabularyObservation(BaseModel):
    session_id: str

    analysis_version: int = Field(ge=1)

    observed_at: str

    suggestion: VocabularySuggestion


class VocabularyCard(BaseModel):
    card_id: str

    expression: str

    normalized_expression: str
    
    enrichment: VocabularyEnrichmentRecord | None = None

    observations: list[VocabularyObservation] = Field(
        default_factory=list,
    )
    
    manually_added: bool = False

    manual_meanings_tr: list[str] | None = Field(
        default=None,
        min_length=1,
        max_length=20,
    )

    manual_examples_it: list[str] | None = Field(
        default=None,
        max_length=20,
    )

    notes: str = Field(
        default="",
        max_length=4000,
    )

    favorite: bool = False

    archived: bool = False

    @field_validator(
        "manual_meanings_tr",
        "manual_examples_it",
    )
    @classmethod
    def validate_manual_values(cls, values):
        if values is None:
            return None

        cleaned = []

        for value in values:
            value = value.strip()

            if not value:
                raise ValueError(
                    "Vocabulary values cannot be empty"
                )

            if len(value) > 1000:
                raise ValueError(
                    "Vocabulary value is too long"
                )

            cleaned.append(value)

        return list(dict.fromkeys(cleaned))

    @property
    def observation_count(self):
        return len(self.observations)

    @property
    def session_count(self):
        return len({
            item.session_id
            for item in self.observations
        })

    @property
    def first_observed_at(self):
        return min(
            (
                item.observed_at
                for item in self.observations
            ),
            default=None,
        )

    @property
    def last_observed_at(self):
        return max(
            (
                item.observed_at
                for item in self.observations
            ),
            default=None,
        )

    @property
    def meanings_tr(self):
        if self.manual_meanings_tr is not None:
            return self.manual_meanings_tr

        values = [
            item.suggestion.meaning_tr
            for item in self.observations
        ]

        if self.enrichment is not None:
            values.extend(
                self.enrichment.content.meanings_tr
            )

        return list(dict.fromkeys(values))

    @property
    def examples_it(self):
        if self.manual_examples_it is not None:
            return self.manual_examples_it

        values = [
            example
            for item in self.observations
            for example in item.suggestion.examples_it
        ]

        if self.enrichment is not None:
            values.extend(
                example.italian
                for example in (
                    self.enrichment.content.examples
                )
            )

        return list(dict.fromkeys(values))

    @property
    def related_expressions(self):
        values = [
            expression
            for item in self.observations
            for expression in (
                item.suggestion.related_expressions
            )
        ]

        if self.enrichment is not None:
            values.extend(
                self.enrichment.content.related_expressions
            )

        return list(dict.fromkeys(values))


class VocabularyMemory(BaseModel):
    version: str = "1.0"

    generated_at: str

    cards: list[VocabularyCard] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    @property
    def card_count(self):
        return len(self.cards)

    @property
    def observation_count(self):
        return sum(
            card.observation_count
            for card in self.cards
        )

    @property
    def source_session_count(self):
        return len({
            observation.session_id
            for card in self.cards
            for observation in card.observations
        })

    def get_card(self, card_id):
        return next(
            (
                card
                for card in self.cards
                if card.card_id == card_id
            ),
            None,
        )