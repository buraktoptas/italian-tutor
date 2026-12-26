from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from .analysis import CEFRLevel, ErrorCategory


class TopicGroup(str, Enum):
    ARTICLES = "articles"
    NOUNS_ADJECTIVES = "nouns_adjectives"
    VERB_TENSES = "verb_tenses"
    VERB_MOODS = "verb_moods"
    VERB_STRUCTURES = "verb_structures"
    PRONOUNS = "pronouns"
    PREPOSITIONS = "prepositions"
    SYNTAX = "syntax"
    VOCABULARY = "vocabulary"
    NATURALNESS = "naturalness"
    PRONUNCIATION = "pronunciation"
    FLUENCY = "fluency"
    REGISTER = "register"
    COMMUNICATION = "communication"


class LearningTopic(BaseModel):
    model_config = ConfigDict(frozen=True)

    topic_id: str = Field(
        pattern=r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$"
    )

    name_it: str = Field(min_length=1)

    name_tr: str = Field(min_length=1)

    group: TopicGroup

    introduced_level: CEFRLevel

    description: str = Field(min_length=1)

    allowed_categories: tuple[ErrorCategory, ...] = Field(
        min_length=1,
    )