from unittest.mock import patch

import pytest

from backend.models.analysis import CEFRLevel
from backend.models.conversation_guidance import (
    ConversationGuidance,
    GuidanceTarget,
)
from backend.models.learning_priority import LearningAction
from backend.prompts.conversation import CONVERSATION_PROMPT
from backend.services.live_conversation import (
    LiveConversationService,
)


@pytest.fixture
def service():
    with patch(
        "backend.services.live_conversation.genai.Client"
    ):
        yield LiveConversationService()


@pytest.fixture
def guidance():
    return ConversationGuidance(
        generated_at="2026-12-26T12:00:00+00:00",
        learner_level=CEFRLevel.B1,
        level_is_provisional=True,
        targets=[
            GuidanceTarget(
                topic_id="comparatives_superlatives",
                topic_name="Comparativi e superlativi",
                action=LearningAction.PRACTICE,
            )
        ],
    )


def test_default_prompt(service):
    assert (
        service.system_instruction
        == CONVERSATION_PROMPT
    )

    assert service.guidance is None
    assert service.guidance_error is None


def test_prepare_adaptive_guidance(service, guidance):
    with patch(
        "backend.services.live_conversation.conversation_guidance"
    ) as builder:
        builder.build_guidance.return_value = guidance

        builder.build_instruction.return_value = (
            "Personalized conversation prompt"
        )

        service.prepare_guidance()

        builder.build_guidance.assert_called_once()

        builder.build_instruction.assert_called_once_with(
            CONVERSATION_PROMPT,
            guidance,
        )

    assert service.guidance == guidance

    assert service.system_instruction == (
        "Personalized conversation prompt"
    )

    assert service.guidance_error is None


def test_guidance_failure_fallback(service):
    with patch(
        "backend.services.live_conversation.conversation_guidance"
    ) as builder:
        builder.build_guidance.side_effect = ValueError(
            "Test failure"
        )

        service.prepare_guidance()

    assert service.guidance is None

    assert service.guidance_error == "ValueError"

    assert service.system_instruction == (
        CONVERSATION_PROMPT
    )


def test_instruction_failure_fallback(
    service,
    guidance,
):
    with patch(
        "backend.services.live_conversation.conversation_guidance"
    ) as builder:
        builder.build_guidance.return_value = guidance

        builder.build_instruction.side_effect = RuntimeError(
            "Prompt construction failed"
        )

        service.prepare_guidance()

    assert service.guidance is None

    assert service.guidance_error == "RuntimeError"

    assert service.system_instruction == (
        CONVERSATION_PROMPT
    )


def test_adaptive_config(service):
    service.system_instruction = (
        "Personalized conversation prompt"
    )

    config = service.get_config()

    assert config.system_instruction == (
        "Personalized conversation prompt"
    )

    assert config.response_modalities == ["AUDIO"]


def test_adaptive_metadata(service, guidance):
    service.guidance = guidance

    metadata = service.get_guidance_metadata()

    assert metadata["status"] == "adaptive"

    assert metadata["guidance"]["learner_level"] == "B1"

    assert metadata["target_topic_ids"] == [
        "comparatives_superlatives"
    ]

    assert metadata["error_type"] is None


def test_general_metadata(service):
    metadata = service.get_guidance_metadata()

    assert metadata["status"] == "general"

    assert metadata["guidance"] is None

    assert metadata["target_topic_ids"] == []


def test_fallback_metadata(service):
    service.guidance_error = "ValueError"

    metadata = service.get_guidance_metadata()

    assert metadata["status"] == "fallback"
    assert metadata["error_type"] == "ValueError"


def test_prompt_character_counts(service):
    service.system_instruction = (
        CONVERSATION_PROMPT + " Additional context"
    )

    metadata = service.get_guidance_metadata()

    assert metadata["prompt_characters"] == len(
        service.system_instruction
    )

    assert metadata["additional_prompt_characters"] == len(
        " Additional context"
    )


def test_recording_saves_guidance(
    service,
    guidance,
    tmp_path,
):
    service.guidance = guidance

    with (
        patch(
            "backend.services.live_conversation.session_storage"
        ) as storage,
        patch(
            "backend.services.live_conversation.SessionRecorder"
        ) as recorder,
        patch.object(
            service,
            "record_event",
        ) as record_event,
    ):
        storage.create_session.return_value = "test-session"

        storage.get_session_path.return_value = tmp_path

        service.start_recording()

        recorder.assert_called_once_with(tmp_path)

        recorder.return_value.start.assert_called_once()

        storage.update_metadata.assert_called_once_with(
            "test-session",
            {
                "recording_finalized": False,
                "conversation_guidance": (
                    service.get_guidance_metadata()
                ),
            },
        )

        record_event.assert_called_once_with(
            "session_started"
        )