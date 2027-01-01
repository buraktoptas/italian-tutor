from pydantic import BaseModel, Field, model_validator

from .analysis import CEFRLevel


class VocabularyExample(BaseModel):
    italian: str = Field(
        min_length=1,
        max_length=500,
    )

    translation_tr: str = Field(
        min_length=1,
        max_length=500,
    )


class VocabularyEnrichmentContent(BaseModel):
    valid_expression: bool

    meanings_tr: list[str] = Field(
        default_factory=list,
        max_length=6,
    )

    part_of_speech_it: str | None = None

    estimated_level: CEFRLevel | None = None

    explanation_tr: str = ""

    examples: list[VocabularyExample] = Field(
        default_factory=list,
        max_length=4,
    )

    related_expressions: list[str] = Field(
        default_factory=list,
        max_length=6,
    )

    feedback_tr: str = ""

    @model_validator(mode="after")
    def validate_content(self):
        if not self.valid_expression:
            if not self.feedback_tr.strip():
                raise ValueError(
                    "Missing invalid expression feedback"
                )

            return self

        if (
            not self.meanings_tr
            or not all(
                value.strip()
                for value in self.meanings_tr
            )
        ):
            raise ValueError(
                "Missing vocabulary meanings"
            )

        if len(self.examples) < 2:
            raise ValueError(
                "At least two examples required"
            )

        if not self.explanation_tr.strip():
            raise ValueError(
                "Missing vocabulary explanation"
            )

        return self


class VocabularyEnrichmentRecord(BaseModel):
    version: str = "1.0"

    prompt_version: str

    expression: str

    model: str

    created_at: str

    content: VocabularyEnrichmentContent

    usage: dict = Field(
        default_factory=dict,
    )