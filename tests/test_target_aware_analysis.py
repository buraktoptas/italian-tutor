import json
from unittest.mock import MagicMock

import pytest

from backend.prompts.audio_analysis import (
    TARGET_ANALYSIS_PROMPT,
    get_analysis_prompt,
    get_analysis_prompt_version,
)
from backend.services.conversation_analyzer import (
    ConversationAnalyzer,
)
from backend.services.session_storage import (
    session_storage,
)


TOPIC_IDS = [
    "adverbial_constructions",
    "comparatives_superlatives",
    "word_class_selection",
]


@pytest.fixture
def analyzer():
    instance = ConversationAnalyzer.__new__(
        ConversationAnalyzer
    )

    instance.client = MagicMock()
    instance.model = "test-model"
    instance.audio_transfer = MagicMock()

    return instance


@pytest.fixture
def metadata():
    return {
        "session_id": "session-1",
        "mode": "free_conversation",
        "language": "it",
        "duration_seconds": 300,
        "status": "completed",
        "conversation_guidance": {
            "status": "adaptive",
            "target_topic_ids": TOPIC_IDS.copy(),
        },
    }


@pytest.fixture
def messages():
    return [
        {
            "message_id": "message-1",
            "speaker": "assistant",
            "text": "Come studi l'italiano?",
        },
        {
            "message_id": "message-2",
            "speaker": "user",
            "text": "Adesso parlo meglio.",
        },
    ]


@pytest.fixture
def prepared_input(
    analyzer,
    metadata,
    messages,
    monkeypatch,
):
    monkeypatch.setattr(
        session_storage,
        "get_metadata",
        lambda session_id: metadata,
    )

    monkeypatch.setattr(
        session_storage,
        "get_transcript",
        lambda session_id: messages,
    )

    return analyzer.prepare_input(
        "session-1"
    )


def test_extract_learning_targets(
    analyzer,
    metadata,
):
    targets = analyzer.get_learning_targets(
        metadata
    )

    assert [
        target["topic_id"]
        for target in targets
    ] == TOPIC_IDS


def test_canonical_topic_names(
    analyzer,
    metadata,
):
    targets = analyzer.get_learning_targets(
        metadata
    )

    assert targets[0]["topic_name"] == (
        "Costruzioni avverbiali"
    )

    assert targets[1]["topic_name"] == (
        "Comparativi e superlativi"
    )


def test_legacy_session_without_guidance(
    analyzer,
    metadata,
):
    metadata.pop("conversation_guidance")

    assert analyzer.get_learning_targets(
        metadata
    ) == []


@pytest.mark.parametrize(
    "guidance",
    [None, [], "invalid", 123],
)
def test_invalid_guidance(
    analyzer,
    metadata,
    guidance,
):
    metadata["conversation_guidance"] = guidance

    assert analyzer.get_learning_targets(
        metadata
    ) == []


def test_empty_target_list(
    analyzer,
    metadata,
):
    metadata["conversation_guidance"][
        "target_topic_ids"
    ] = []

    assert analyzer.get_learning_targets(
        metadata
    ) == []


def test_invalid_target_list(
    analyzer,
    metadata,
):
    metadata["conversation_guidance"][
        "target_topic_ids"
    ] = "comparatives_superlatives"

    assert analyzer.get_learning_targets(
        metadata
    ) == []


def test_duplicate_targets_removed(
    analyzer,
    metadata,
):
    metadata["conversation_guidance"][
        "target_topic_ids"
    ] = [
        TOPIC_IDS[0],
        TOPIC_IDS[0],
        TOPIC_IDS[1],
    ]

    targets = analyzer.get_learning_targets(
        metadata
    )

    assert len(targets) == 2


def test_unknown_targets_ignored(
    analyzer,
    metadata,
):
    metadata["conversation_guidance"][
        "target_topic_ids"
    ] = [
        "unknown_topic",
        TOPIC_IDS[0],
    ]

    targets = analyzer.get_learning_targets(
        metadata
    )

    assert len(targets) == 1

    assert targets[0]["topic_id"] == (
        TOPIC_IDS[0]
    )


def test_invalid_target_values_ignored(
    analyzer,
    metadata,
):
    metadata["conversation_guidance"][
        "target_topic_ids"
    ] = [
        None,
        123,
        {},
        [],
        TOPIC_IDS[0],
    ]

    targets = analyzer.get_learning_targets(
        metadata
    )

    assert len(targets) == 1


def test_maximum_three_targets(
    analyzer,
    metadata,
):
    metadata["conversation_guidance"][
        "target_topic_ids"
    ].append("modal_verbs_infinitive")

    targets = analyzer.get_learning_targets(
        metadata
    )

    assert len(targets) == 3


def test_prepare_input_includes_targets(
    prepared_input,
):
    assert "learning_targets" in prepared_input

    assert len(
        prepared_input["learning_targets"]
    ) == 3


def test_prepare_input_preserves_transcript(
    prepared_input,
    messages,
):
    assert prepared_input["messages"] == messages


def test_legacy_input_without_targets(
    analyzer,
    metadata,
    messages,
    monkeypatch,
):
    metadata.pop("conversation_guidance")

    monkeypatch.setattr(
        session_storage,
        "get_metadata",
        lambda session_id: metadata,
    )

    monkeypatch.setattr(
        session_storage,
        "get_transcript",
        lambda session_id: messages,
    )

    result = analyzer.prepare_input(
        "session-1"
    )

    assert "learning_targets" not in result


@pytest.mark.parametrize(
    "audio_available",
    [False, True],
)
def test_target_prompt_enabled(
    audio_available,
):
    prompt = get_analysis_prompt(
        audio_available=audio_available,
        target_aware=True,
    )

    assert TARGET_ANALYSIS_PROMPT in prompt


@pytest.mark.parametrize(
    "audio_available",
    [False, True],
)
def test_target_prompt_disabled(
    audio_available,
):
    prompt = get_analysis_prompt(
        audio_available=audio_available,
    )

    assert TARGET_ANALYSIS_PROMPT not in prompt


def test_target_prompt_no_false_errors():
    assert (
        "An unobserved target is not an incorrect usage"
        in TARGET_ANALYSIS_PROMPT
    )


def test_target_prompt_independent_production():
    assert (
        "Independently produced correct expressions"
        in TARGET_ANALYSIS_PROMPT
    )


def test_target_prompt_preserves_other_topics():
    assert (
        "Evaluate non-target topics as thoroughly as usual"
        in TARGET_ANALYSIS_PROMPT
    )


def test_transcript_target_version():
    original = get_analysis_prompt_version(
        False
    )

    assert get_analysis_prompt_version(
        audio_available=False,
        target_aware=True,
    ) == f"{original}+targets-1.0"


def test_audio_target_version():
    original = get_analysis_prompt_version(
        True
    )

    assert get_analysis_prompt_version(
        audio_available=True,
        target_aware=True,
    ) == f"{original}+targets-1.0"


def test_target_aware_config(
    analyzer,
):
    config = analyzer.get_config(
        target_aware=True
    )

    assert TARGET_ANALYSIS_PROMPT in (
        config.system_instruction
    )


def test_standard_config_unchanged(
    analyzer,
):
    config = analyzer.get_config()

    assert TARGET_ANALYSIS_PROMPT not in (
        config.system_instruction
    )


def test_transcript_request_includes_targets(
    analyzer,
    prepared_input,
):
    analyzer.generate_response(
        prepared_input
    )

    kwargs = (
        analyzer.client.models.generate_content
        .call_args.kwargs
    )

    data = json.loads(
        kwargs["contents"]
    )

    assert len(data["learning_targets"]) == 3

    assert TARGET_ANALYSIS_PROMPT in (
        kwargs["config"].system_instruction
    )


def test_request_without_targets(
    analyzer,
    prepared_input,
):
    prepared_input.pop("learning_targets")

    analyzer.generate_response(
        prepared_input
    )

    kwargs = (
        analyzer.client.models.generate_content
        .call_args.kwargs
    )

    assert TARGET_ANALYSIS_PROMPT not in (
        kwargs["config"].system_instruction
    )


def test_multimodal_request_includes_targets(
    analyzer,
    prepared_input,
):
    audio_info = MagicMock()
    audio_part = MagicMock()

    prepared_input["audio_available"] = True

    analyzer.audio_transfer.prepare_audio.return_value \
        .__enter__.return_value = audio_part

    analyzer.generate_response(
        prepared_input,
        audio_info,
    )

    kwargs = (
        analyzer.client.models.generate_content
        .call_args.kwargs
    )

    contents = kwargs["contents"]

    assert len(contents) == 2

    data = json.loads(
        contents[0].text
    )

    assert len(data["learning_targets"]) == 3

    assert contents[1] is audio_part

    assert TARGET_ANALYSIS_PROMPT in (
        kwargs["config"].system_instruction
    )