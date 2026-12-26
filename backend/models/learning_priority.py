from enum import Enum

from pydantic import BaseModel, Field

from .analysis import CEFRLevel
from .learning_trend import TrendDirection
from .topic_mastery import MasteryStatus


class PriorityLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class LearningAction(str, Enum):
    LESSON = "lesson"
    PRACTICE = "practice"
    REVIEW = "review"


class PracticeExample(BaseModel):
    original: str

    corrected: str

    natural_alternative: str | None = None

    explanation_tr: str

    session_id: str


class PriorityItem(BaseModel):
    topic_id: str

    topic_name: str

    priority: PriorityLevel

    action: LearningAction

    mastery_status: MasteryStatus

    trend: TrendDirection

    lifetime_errors: int = Field(ge=0)

    recent_errors: int = Field(ge=0)

    error_sessions: int = Field(ge=0)

    recent_error_sessions: int = Field(ge=0)

    recent_accuracy: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    assessment_mismatch: bool = False

    reasons_tr: list[str] = Field(
        default_factory=list,
    )

    examples: list[PracticeExample] = Field(
        default_factory=list,
    )


class LearningPlan(BaseModel):
    version: str = "1.0"

    generated_at: str

    learner_level: CEFRLevel | None = None
    
    conversation_level: CEFRLevel | None = None

    level_is_provisional: bool = False

    priorities: list[PriorityItem] = Field(
        default_factory=list,
    )

    conversation_topic_ids: list[str] = Field(
        default_factory=list,
        max_length=3,
    )

    lesson_topic_ids: list[str] = Field(
        default_factory=list,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    def get_topic(self, topic_id):
        return next(
            (
                item
                for item in self.priorities
                if item.topic_id == topic_id
            ),
            None,
        )