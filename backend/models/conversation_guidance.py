from pydantic import BaseModel, Field

from .analysis import CEFRLevel
from .learning_priority import LearningAction


class GuidanceExample(BaseModel):
    original: str

    corrected: str

    natural_alternative: str | None = None


class GuidanceTarget(BaseModel):
    topic_id: str

    topic_name: str

    action: LearningAction

    example: GuidanceExample | None = None


class ConversationGuidance(BaseModel):
    version: str = "1.0"

    generated_at: str

    learner_level: CEFRLevel | None = None

    conversation_level: CEFRLevel | None = None

    level_is_provisional: bool = False

    targets: list[GuidanceTarget] = Field(
        default_factory=list,
        max_length=3,
    )

    warnings: list[str] = Field(
        default_factory=list,
    )

    @property
    def adaptive_enabled(self):
        return bool(
            self.learner_level is not None
            or self.conversation_level is not None
            or self.targets
        )

    @property
    def target_topic_ids(self):
        return [
            target.topic_id
            for target in self.targets
        ]