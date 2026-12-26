from ..catalogs.learning_topics import (
    LEARNING_TOPICS,
    LEARNING_TOPIC_CATALOG_VERSION,
)
from ..models.learning_topic import TopicGroup


class LearningTopicRegistryError(ValueError):
    pass


class LearningTopicRegistry:
    def __init__(self, topics=None):
        self.version = LEARNING_TOPIC_CATALOG_VERSION
        self.topics = {}

        for topic in (
            LEARNING_TOPICS if topics is None else topics
        ):
            if topic.topic_id in self.topics:
                raise LearningTopicRegistryError(
                    f"Duplicate topic ID: {topic.topic_id}"
                )

            self.topics[topic.topic_id] = topic

    def exists(self, topic_id):
        return topic_id in self.topics

    def get_topic(self, topic_id):
        return self.topics.get(topic_id)

    def require_topic(self, topic_id):
        topic = self.get_topic(topic_id)

        if topic is None:
            raise LearningTopicRegistryError(
                f"Unknown learning topic: {topic_id}"
            )

        return topic

    def list_topics(self, group=None, level=None):
        return [
            topic
            for topic in self.topics.values()
            if (group is None or topic.group == group)
            and (
                level is None
                or topic.introduced_level == level
            )
        ]

    def is_pronunciation_topic(self, topic_id):
        topic = self.get_topic(topic_id)

        return (
            topic is not None
            and topic.group == TopicGroup.PRONUNCIATION
        )

    def is_category_allowed(self, topic_id, category):
        topic = self.require_topic(topic_id)

        return category in topic.allowed_categories

    def validate_category(self, topic_id, category):
        if not self.is_category_allowed(
            topic_id,
            category,
        ):
            raise LearningTopicRegistryError(
                f"Category {category} is not allowed "
                f"for topic {topic_id}"
            )

    def get_prompt_catalog(self, audio_available=False):
        topics = [
            topic
            for topic in self.topics.values()
            if audio_available
            or topic.group != TopicGroup.PRONUNCIATION
        ]

        return "\n".join(
            f"{topic.topic_id}: {topic.name_it}"
            for topic in topics
        )

    def get_prompt_instruction(self, audio_available=False):
        catalog = self.get_prompt_catalog(
            audio_available=audio_available
        )

        return f"""
LEARNING TOPIC REGISTRY

Catalog version: {self.version}

Use the following canonical learning topic IDs and
Italian topic names for mistakes, correct_usages,
topic_assessments and learning_priorities.

Select the most specific applicable topic.

Do not create alternative IDs for topics already
represented in the catalog.

Use the same topic ID consistently across all sections
of the analysis.

Classify mistakes according to their underlying
linguistic cause.

A topic ID does not automatically establish that
a linguistic error has occurred.

If no existing topic accurately represents a genuine
linguistic observation, use a descriptive snake_case
topic ID instead of forcing an incorrect classification.

Do not create learning priorities or topic assessments
for topics outside the catalog.

Do not assess pronunciation topics when audio
is unavailable.

CANONICAL LEARNING TOPICS

{catalog}
"""

    def normalize_topic(self, item):
        topic = self.get_topic(item.topic_id)

        if topic is not None:
            item.topic_name = topic.name_it

        return topic

    def normalize_analysis(
        self,
        result,
        audio_available=False,
    ):
        warnings = []
        incompatible_topics = set()

        collections = (
            result.mistakes,
            result.correct_usages,
            result.topic_assessments,
            result.learning_priorities,
        )

        for collection in collections:
            for item in collection:
                if (
                    not audio_available
                    and (
                        self.is_pronunciation_topic(
                            item.topic_id
                        )
                        or item.topic_id.startswith(
                            "pronunciation_"
                        )
                    )
                ):
                    raise LearningTopicRegistryError(
                        "Pronunciation topics require audio"
                    )

                topic = self.normalize_topic(item)

                if topic is None:
                    warnings.append(
                        f"Unknown learning topic: "
                        f"{item.topic_id}"
                    )

        for mistake in result.mistakes:
            if not self.exists(mistake.topic_id):
                continue

            if not self.is_category_allowed(
                mistake.topic_id,
                mistake.category,
            ):
                incompatible_topics.add(
                    mistake.topic_id
                )

                warnings.append(
                    f"Incompatible category: "
                    f"{mistake.category.value} / "
                    f"{mistake.topic_id}"
                )

        result.topic_assessments = [
            item
            for item in result.topic_assessments
            if self.exists(item.topic_id)
            and item.topic_id not in incompatible_topics
        ]

        result.learning_priorities = [
            item
            for item in result.learning_priorities
            if self.exists(item.topic_id)
            and item.topic_id not in incompatible_topics
        ]

        return list(dict.fromkeys(warnings))

    def get_statistics(self):
        return {
            "version": self.version,
            "total_topics": len(self.topics),
            "by_group": {
                group.value: len(
                    self.list_topics(group=group)
                )
                for group in TopicGroup
            },
            "pronunciation_topics": len(
                self.list_topics(
                    group=TopicGroup.PRONUNCIATION
                )
            ),
        }


learning_topic_registry = LearningTopicRegistry()