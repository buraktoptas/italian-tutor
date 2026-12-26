from enum import Enum

from pydantic import BaseModel, Field, model_validator

from .learning_attempt import (
    CorrectionKind,
    LearningData,
)

class ErrorCategory(str, Enum):
    GRAMMAR = "grammar"
    VOCABULARY = "vocabulary"
    NATURALNESS = "naturalness"
    PRONUNCIATION = "pronunciation"
    SYNTAX = "syntax"
    REGISTER = "register"
    LITERAL_TRANSLATION = "literal_translation"
    FLUENCY = "fluency"


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    SUGGESTION = "suggestion"


class CEFRLevel(str, Enum):
    A1 = "A1"
    A2 = "A2"
    B1 = "B1"
    B2 = "B2"
    C1 = "C1"
    C2 = "C2"


class Register(str, Enum):
    INFORMAL = "informal"
    NEUTRAL = "neutral"
    FORMAL = "formal"
    PROFESSIONAL = "professional"


class EvidenceSource(str, Enum):
    TRANSCRIPT = "transcript"
    AUDIO = "audio"
    BOTH = "both"


class Evidence(BaseModel):
    message_id: str | None = None

    source: EvidenceSource

    quote: str
    
    quote_start: int | None = Field(
        default=None,
        ge=0,
    )

    expression_start: int | None = Field(
        default=None,
        ge=0,
    )

    audio_start_seconds: float | None = Field(
        default=None,
        ge=0,
    )

    audio_end_seconds: float | None = Field(
        default=None,
        ge=0,
    )

    confidence: float = Field(
        ge=0,
        le=1,
    )

    @model_validator(mode="after")
    def validate_audio_range(self):
        start = self.audio_start_seconds
        end = self.audio_end_seconds

        if (start is None) != (end is None):
            raise ValueError(
                "Both audio timestamps must be provided"
            )

        if start is not None and end <= start:
            raise ValueError(
                "Audio end must be greater than start"
            )

        return self

class CorrectionKind(str, Enum):
    SELF = "self"
    TUTOR_ASSISTED = "tutor_assisted"


class ObservedCorrection(BaseModel):
    kind: CorrectionKind

    expression: str = Field(min_length=1)

    evidence: Evidence

    tutor_evidence: Evidence | None = None

class Mistake(BaseModel):
    category: ErrorCategory

    severity: Severity

    topic_id: str

    topic_name: str

    original: str

    corrected: str

    natural_alternative: str | None = None

    explanation_tr: str

    examples_it: list[str] = Field(
        default_factory=list,
    )

    evidence: Evidence

    possible_transcription_error: bool = False
    
    observed_correction: ObservedCorrection | None = None

    @model_validator(mode="after")
    def validate_pronunciation_evidence(self):
        if (
            self.category == ErrorCategory.PRONUNCIATION
            and self.evidence.source
            == EvidenceSource.TRANSCRIPT
        ):
            raise ValueError(
                "Pronunciation assessment requires audio"
            )

        return self


class CorrectUsage(BaseModel):
    topic_id: str

    topic_name: str

    expression: str

    explanation_tr: str

    evidence: Evidence


class CorrectedMessage(BaseModel):
    message_id: str

    original: str

    corrected: str

    natural: str

    meaning_preserved: bool

    confidence: float = Field(
        ge=0,
        le=1,
    )


class VocabularySuggestion(BaseModel):
    expression: str

    meaning_tr: str

    explanation_tr: str

    language_register: Register

    estimated_level: CEFRLevel | None = None

    examples_it: list[str] = Field(
        default_factory=list,
    )

    related_expressions: list[str] = Field(
        default_factory=list,
    )

    reason_tr: str


class TopicAssessment(BaseModel):
    topic_id: str

    topic_name: str

    opportunities: int = Field(ge=0)

    correct_uses: int = Field(ge=0)

    incorrect_uses: int = Field(ge=0)

    uncertain_uses: int = Field(
        default=0,
        ge=0,
    )

    explanation_tr: str

    @model_validator(mode="after")
    def validate_attempts(self):
        total = (
            self.correct_uses
            + self.incorrect_uses
            + self.uncertain_uses
        )

        if total != self.opportunities:
            raise ValueError(
                "Usage counts must match opportunities"
            )

        return self


class SkillAssessment(BaseModel):
    score: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    estimated_level: CEFRLevel | None = None

    confidence: float = Field(
        ge=0,
        le=1,
    )

    explanation_tr: str

    strengths_tr: list[str] = Field(
        default_factory=list,
    )

    weaknesses_tr: list[str] = Field(
        default_factory=list,
    )


class FluencyMetrics(BaseModel):
    user_speaking_seconds: float | None = Field(
        default=None,
        ge=0,
    )

    words_per_minute: float | None = Field(
        default=None,
        ge=0,
    )

    filler_count: int | None = Field(
        default=None,
        ge=0,
    )

    repetition_count: int | None = Field(
        default=None,
        ge=0,
    )

    hesitation_count: int | None = Field(
        default=None,
        ge=0,
    )

    self_correction_count: int | None = Field(
        default=None,
        ge=0,
    )


class ConversationAssessment(BaseModel):
    estimated_level: CEFRLevel | None = None

    confidence: float = Field(
        ge=0,
        le=1,
    )

    grammar: SkillAssessment

    vocabulary: SkillAssessment

    naturalness: SkillAssessment

    pronunciation: SkillAssessment

    fluency: SkillAssessment

    comprehension: SkillAssessment

    fluency_metrics: FluencyMetrics

    overall_feedback_tr: str

    limitations_tr: list[str] = Field(
        default_factory=list,
    )


class LearningPriority(BaseModel):
    topic_id: str

    topic_name: str

    priority: int = Field(
        ge=1,
        le=5,
    )

    reason_tr: str

    learning_objective_tr: str

    practice_examples_it: list[str] = Field(
        default_factory=list,
    )


class ConversationAnalysis(BaseModel):
    title_it: str

    summary_it: str

    summary_tr: str

    conversation_topics: list[str] = Field(
        default_factory=list,
    )

    assessment: ConversationAssessment

    corrected_messages: list[CorrectedMessage] = Field(
        default_factory=list,
    )

    mistakes: list[Mistake] = Field(
        default_factory=list,
    )

    correct_usages: list[CorrectUsage] = Field(
        default_factory=list,
    )

    topic_assessments: list[TopicAssessment] = Field(
        default_factory=list,
    )

    vocabulary_suggestions: list[VocabularySuggestion] = Field(
        default_factory=list,
    )

    learning_priorities: list[LearningPriority] = Field(
        default_factory=list,
        max_length=5,
    )

    next_conversation_goals: list[str] = Field(
        default_factory=list,
        max_length=3,
    )

    next_conversation_guidance_it: str


class AnalysisRecord(BaseModel):
    session_id: str

    model: str

    created_at: str

    schema_version: str = "1.1"

    prompt_version: str

    topic_catalog_version: str | None = None

    validation_warnings: list[str] = Field(
        default_factory=list,
    )

    audio_analyzed: bool = False

    usage: dict = Field(
        default_factory=dict,
    )

    result: ConversationAnalysis

    learning_data: LearningData | None = None