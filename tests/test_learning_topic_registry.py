import pytest

from pydantic import ValidationError

from backend.catalogs.learning_topics import (
    LEARNING_TOPICS,
    LEARNING_TOPIC_CATALOG_VERSION,
)
from backend.models.analysis import (
    CEFRLevel,
    ErrorCategory,
)
from backend.models.learning_topic import (
    LearningTopic,
    TopicGroup,
)
from backend.services.learning_topic_registry import (
    LearningTopicRegistry,
    LearningTopicRegistryError,
)
from types import SimpleNamespace

from backend.models.analysis import Severity

@pytest.fixture
def registry():
    return LearningTopicRegistry()


@pytest.fixture
def sample_topic():
    return LearningTopic(
        topic_id="test_topic",
        name_it="Argomento di prova",
        name_tr="Test konusu",
        group=TopicGroup.SYNTAX,
        introduced_level=CEFRLevel.A2,
        description="A test learning topic.",
        allowed_categories=(
            ErrorCategory.GRAMMAR,
            ErrorCategory.SYNTAX,
        ),
    )


def test_catalog_exists():
    assert LEARNING_TOPICS


def test_catalog_version():
    assert LEARNING_TOPIC_CATALOG_VERSION == "1.0"


def test_unique_topic_ids():
    ids = [
        topic.topic_id
        for topic in LEARNING_TOPICS
    ]

    assert len(ids) == len(set(ids))


def test_registry_contains_catalog(registry):
    assert len(registry.list_topics()) == len(
        LEARNING_TOPICS
    )


def test_registry_version(registry):
    assert registry.version == (
        LEARNING_TOPIC_CATALOG_VERSION
    )


def test_known_topic_exists(registry):
    assert registry.exists("modal_verbs_infinitive")


def test_unknown_topic_does_not_exist(registry):
    assert not registry.exists("unknown_topic")


def test_get_known_topic(registry):
    topic = registry.get_topic(
        "modal_verbs_infinitive"
    )

    assert topic.name_it == "Verbi modali con infinito"
    assert topic.group == TopicGroup.VERB_STRUCTURES


def test_get_unknown_topic(registry):
    assert registry.get_topic("unknown_topic") is None


def test_require_known_topic(registry):
    assert registry.require_topic(
        "present_tense"
    ).topic_id == "present_tense"


def test_require_unknown_topic(registry):
    with pytest.raises(
        LearningTopicRegistryError,
        match="Unknown learning topic",
    ):
        registry.require_topic("unknown_topic")


def test_duplicate_topic_rejected(sample_topic):
    with pytest.raises(
        LearningTopicRegistryError,
        match="Duplicate topic ID",
    ):
        LearningTopicRegistry(
            topics=[sample_topic, sample_topic]
        )


def test_custom_registry(sample_topic):
    registry = LearningTopicRegistry(
        topics=[sample_topic]
    )

    assert len(registry.list_topics()) == 1
    assert registry.exists("test_topic")


def test_empty_registry():
    registry = LearningTopicRegistry(topics=[])

    assert registry.list_topics() == []


def test_filter_by_group(registry):
    topics = registry.list_topics(
        group=TopicGroup.PRONUNCIATION
    )

    assert topics

    assert all(
        topic.group == TopicGroup.PRONUNCIATION
        for topic in topics
    )


def test_filter_by_level(registry):
    topics = registry.list_topics(level=CEFRLevel.B1)

    assert topics

    assert all(
        topic.introduced_level == CEFRLevel.B1
        for topic in topics
    )


def test_filter_by_group_and_level(registry):
    topics = registry.list_topics(
        group=TopicGroup.VERB_TENSES,
        level=CEFRLevel.A2,
    )

    assert topics

    assert all(
        topic.group == TopicGroup.VERB_TENSES
        and topic.introduced_level == CEFRLevel.A2
        for topic in topics
    )


def test_all_groups_covered(registry):
    for group in TopicGroup:
        assert registry.list_topics(group=group)


def test_all_cefr_levels_covered(registry):
    for level in CEFRLevel:
        assert registry.list_topics(level=level)


def test_pronunciation_topic_detection(registry):
    assert registry.is_pronunciation_topic(
        "pronunciation_double_consonants"
    )


def test_grammar_not_pronunciation(registry):
    assert not registry.is_pronunciation_topic(
        "present_tense"
    )


def test_unknown_pronunciation_topic(registry):
    assert not registry.is_pronunciation_topic(
        "pronunciation_unknown"
    )


def test_allowed_category(registry):
    assert registry.is_category_allowed(
        "modal_verbs_infinitive",
        ErrorCategory.GRAMMAR,
    )


def test_disallowed_category(registry):
    assert not registry.is_category_allowed(
        "modal_verbs_infinitive",
        ErrorCategory.PRONUNCIATION,
    )


def test_validate_allowed_category(registry):
    registry.validate_category(
        "word_class_selection",
        ErrorCategory.VOCABULARY,
    )


def test_validate_disallowed_category(registry):
    with pytest.raises(
        LearningTopicRegistryError,
        match="is not allowed",
    ):
        registry.validate_category(
            "word_class_selection",
            ErrorCategory.PRONUNCIATION,
        )


def test_pronunciation_categories(registry):
    topics = registry.list_topics(
        group=TopicGroup.PRONUNCIATION
    )

    assert all(
        topic.allowed_categories
        == (ErrorCategory.PRONUNCIATION,)
        for topic in topics
    )


def test_transcript_catalog_excludes_pronunciation(
    registry,
):
    catalog = registry.get_prompt_catalog(False)

    assert "pronunciation_double_consonants:" not in catalog
    assert "modal_verbs_infinitive:" in catalog


def test_audio_catalog_includes_pronunciation(registry):
    catalog = registry.get_prompt_catalog(True)

    assert "pronunciation_double_consonants:" in catalog
    assert "modal_verbs_infinitive:" in catalog


def test_prompt_catalog_uses_canonical_name(registry):
    catalog = registry.get_prompt_catalog()

    assert (
        "modal_verbs_infinitive: Verbi modali con infinito"
        in catalog
    )


def test_prompt_catalog_is_compact(registry):
    catalog = registry.get_prompt_catalog()

    assert "allowed_categories" not in catalog
    assert "introduced_level" not in catalog


def test_catalog_statistics(registry):
    statistics = registry.get_statistics()

    assert statistics["total_topics"] == len(
        LEARNING_TOPICS
    )

    assert sum(
        statistics["by_group"].values()
    ) == statistics["total_topics"]

    assert statistics["pronunciation_topics"] == 11


@pytest.mark.parametrize(
    "topic_id",
    [
        "InvalidTopic",
        "invalid-topic",
        "invalid topic",
        "",
        "123_topic",
    ],
)
def test_invalid_topic_id(sample_topic, topic_id):
    data = sample_topic.model_dump()
    data["topic_id"] = topic_id

    with pytest.raises(ValidationError):
        LearningTopic.model_validate(data)


def test_empty_categories_rejected(sample_topic):
    data = sample_topic.model_dump()
    data["allowed_categories"] = []

    with pytest.raises(ValidationError):
        LearningTopic.model_validate(data)


def test_topic_is_immutable(sample_topic):
    with pytest.raises(ValidationError):
        sample_topic.name_it = "Changed name"


@pytest.mark.parametrize(
    "topic_id",
    [
        "modal_verbs_infinitive",
        "word_class_selection",
        "adverbial_constructions",
        "comparatives_superlatives",
        "noun_adjective_agreement",
        "communication_opinion",
        "communication_repair",
        "articles_elision",
        "redundancy",
        "adverb_placement",
    ],
)
def test_required_learning_topics_exist(
    registry,
    topic_id,
):
    assert registry.exists(topic_id)
    
@pytest.fixture
def analysis_result():
    return SimpleNamespace(
        mistakes=[
            SimpleNamespace(
                topic_id="modal_verbs_infinitive",
                topic_name="Incorrect topic name",
                category=ErrorCategory.GRAMMAR,
                severity=Severity.HIGH,
            )
        ],
        correct_usages=[
            SimpleNamespace(
                topic_id="present_tense",
                topic_name="Present",
            )
        ],
        topic_assessments=[
            SimpleNamespace(
                topic_id="modal_verbs_infinitive",
                topic_name="Modal verbs",
            )
        ],
        learning_priorities=[
            SimpleNamespace(
                topic_id="modal_verbs_infinitive",
                topic_name="Modal verbs",
            )
        ],
    )


def test_prompt_instruction_contains_catalog(registry):
    prompt = registry.get_prompt_instruction()

    assert "LEARNING TOPIC REGISTRY" in prompt
    assert "modal_verbs_infinitive:" in prompt
    assert "Catalog version: 1.0" in prompt


def test_prompt_instruction_excludes_pronunciation(
    registry,
):
    prompt = registry.get_prompt_instruction(False)

    assert "pronunciation_double_consonants:" not in prompt


def test_prompt_instruction_includes_pronunciation(
    registry,
):
    prompt = registry.get_prompt_instruction(True)

    assert "pronunciation_double_consonants:" in prompt


def test_normalize_known_topic(
    registry,
    analysis_result,
):
    mistake = analysis_result.mistakes[0]

    registry.normalize_topic(mistake)

    assert mistake.topic_name == (
        "Verbi modali con infinito"
    )


def test_normalize_unknown_topic(registry):
    item = SimpleNamespace(
        topic_id="unknown_topic",
        topic_name="Unknown",
    )

    assert registry.normalize_topic(item) is None
    assert item.topic_name == "Unknown"


def test_normalize_all_collections(
    registry,
    analysis_result,
):
    warnings = registry.normalize_analysis(
        analysis_result
    )

    assert warnings == []

    assert analysis_result.mistakes[0].topic_name == (
        "Verbi modali con infinito"
    )

    assert (
        analysis_result.correct_usages[0].topic_name
        == "Presente indicativo"
    )

    assert (
        analysis_result.topic_assessments[0].topic_name
        == "Verbi modali con infinito"
    )

    assert (
        analysis_result.learning_priorities[0].topic_name
        == "Verbi modali con infinito"
    )


def test_unknown_mistake_preserved(
    registry,
    analysis_result,
):
    analysis_result.mistakes[0].topic_id = (
        "unknown_topic"
    )

    warnings = registry.normalize_analysis(
        analysis_result
    )

    assert len(analysis_result.mistakes) == 1

    assert (
        "Unknown learning topic: unknown_topic"
        in warnings
    )


def test_unknown_priority_removed(
    registry,
    analysis_result,
):
    analysis_result.learning_priorities[0].topic_id = (
        "unknown_topic"
    )

    registry.normalize_analysis(analysis_result)

    assert analysis_result.learning_priorities == []


def test_unknown_topic_assessment_removed(
    registry,
    analysis_result,
):
    analysis_result.topic_assessments[0].topic_id = (
        "unknown_topic"
    )

    registry.normalize_analysis(analysis_result)

    assert analysis_result.topic_assessments == []


def test_incompatible_category_warning(
    registry,
    analysis_result,
):
    analysis_result.mistakes[0].category = (
        ErrorCategory.VOCABULARY
    )

    warnings = registry.normalize_analysis(
        analysis_result
    )

    assert any(
        "Incompatible category" in warning
        for warning in warnings
    )

    assert len(analysis_result.mistakes) == 1


def test_incompatible_topic_assessment_removed(
    registry,
    analysis_result,
):
    analysis_result.mistakes[0].category = (
        ErrorCategory.VOCABULARY
    )

    registry.normalize_analysis(analysis_result)

    assert analysis_result.topic_assessments == []


def test_incompatible_priority_removed(
    registry,
    analysis_result,
):
    analysis_result.mistakes[0].category = (
        ErrorCategory.VOCABULARY
    )

    registry.normalize_analysis(analysis_result)

    assert analysis_result.learning_priorities == []


@pytest.mark.parametrize(
    "collection_name",
    [
        "mistakes",
        "correct_usages",
        "topic_assessments",
        "learning_priorities",
    ],
)
def test_pronunciation_topic_requires_audio(
    registry,
    analysis_result,
    collection_name,
):
    collection = getattr(
        analysis_result,
        collection_name,
    )

    collection[0].topic_id = (
        "pronunciation_double_consonants"
    )

    with pytest.raises(
        LearningTopicRegistryError,
        match="Pronunciation topics require audio",
    ):
        registry.normalize_analysis(
            analysis_result,
            audio_available=False,
        )


def test_pronunciation_topic_allowed_with_audio(
    registry,
    analysis_result,
):
    analysis_result.mistakes[0].topic_id = (
        "pronunciation_double_consonants"
    )

    analysis_result.mistakes[0].category = (
        ErrorCategory.PRONUNCIATION
    )

    warnings = registry.normalize_analysis(
        analysis_result,
        audio_available=True,
    )

    assert warnings == []


def test_duplicate_warnings_removed(
    registry,
    analysis_result,
):
    analysis_result.topic_assessments[0].topic_id = (
        "unknown_topic"
    )

    analysis_result.learning_priorities[0].topic_id = (
        "unknown_topic"
    )

    warnings = registry.normalize_analysis(
        analysis_result
    )

    assert warnings.count(
        "Unknown learning topic: unknown_topic"
    ) == 1


def test_comparative_naturalness_allowed(registry):
    assert registry.is_category_allowed(
        "comparatives_superlatives",
        ErrorCategory.NATURALNESS,
    )