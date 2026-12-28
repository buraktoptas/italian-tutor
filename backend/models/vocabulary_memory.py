from pydantic import BaseModel, Field

from .analysis import VocabularySuggestion


class VocabularyObservation(BaseModel):
    session_id: str

    analysis_version: int = Field(ge=1)

    observed_at: str

    suggestion: VocabularySuggestion


class VocabularyCard(BaseModel):
    card_id: str

    expression: str

    normalized_expression: str

    observations: list[VocabularyObservation] = Field(
        default_factory=list,
    )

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
        return list(dict.fromkeys(
            item.suggestion.meaning_tr
            for item in self.observations
        ))

    @property
    def examples_it(self):
        return list(dict.fromkeys(
            example
            for item in self.observations
            for example in item.suggestion.examples_it
        ))

    @property
    def related_expressions(self):
        return list(dict.fromkeys(
            expression
            for item in self.observations
            for expression in (
                item.suggestion.related_expressions
            )
        ))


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