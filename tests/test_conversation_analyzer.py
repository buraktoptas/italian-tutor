import json
from unittest.mock import MagicMock

import pytest

from backend.models.analysis import (
    ConversationAnalysis,
)
from backend.services import conversation_analyzer
from backend.services.conversation_analyzer import (
    AnalysisValidationError,
    ConversationAnalyzer,
)
from backend.services.session_storage import SessionStorage
import wave

from google.genai import types

from backend.config import settings
from backend.prompts.audio_analysis import (
    get_analysis_prompt,
    get_analysis_prompt_version,
)
from backend.services.audio_transfer import (
    AudioTransferError,
)

from backend.services.learning_topic_registry import (
    learning_topic_registry,
)

@pytest.fixture
def storage(tmp_path, monkeypatch):
    instance = SessionStorage(
        tmp_path / "sessions"
    )

    monkeypatch.setattr(
        conversation_analyzer,
        "session_storage",
        instance,
    )

    return instance


@pytest.fixture
def analyzer(storage, monkeypatch):
    client = MagicMock()

    monkeypatch.setattr(
        conversation_analyzer.genai,
        "Client",
        MagicMock(return_value=client),
    )

    instance = ConversationAnalyzer()

    yield instance

    instance.close()


@pytest.fixture
def session_id(storage):
    session_id = storage.create_session()

    storage.save_transcript(
        session_id,
        [
            {
                "message_id": "tutor-1",
                "speaker": "assistant",
                "text": "Come è andata la giornata?",
                "status": "completed",
            },
            {
                "message_id": "user-1",
                "speaker": "user",
                "text": "Ieri ho andato al supermercato.",
                "status": "completed",
            },
        ],
    )

    storage.finish_session(
        session_id,
        duration_seconds=30,
    )

    return session_id


@pytest.fixture
def analysis_data():
    skill = {
        "score": 60,
        "estimated_level": "B1",
        "confidence": 0.5,
        "explanation_tr": "Sınırlı değerlendirme.",
    }

    return {
        "title_it": "La giornata",
        "summary_it": "Una conversazione quotidiana.",
        "summary_tr": "Günlük hayat hakkında konuşma.",
        "assessment": {
            "estimated_level": "B1",
            "confidence": 0.4,
            "grammar": skill.copy(),
            "vocabulary": skill.copy(),
            "naturalness": skill.copy(),
            "fluency": skill.copy(),
            "comprehension": skill.copy(),
            "pronunciation": {
                "score": None,
                "estimated_level": None,
                "confidence": 0,
                "explanation_tr": "Ses mevcut değil.",
            },
            "fluency_metrics": {},
            "overall_feedback_tr": "Temel yapıları geliştir.",
        },
        "corrected_messages": [
            {
                "message_id": "user-1",
                "original": (
                    "Ieri ho andato al supermercato."
                ),
                "corrected": (
                    "Ieri sono andato al supermercato."
                ),
                "natural": (
                    "Ieri sono andato al supermercato."
                ),
                "meaning_preserved": True,
                "confidence": 0.95,
            },
        ],
        "mistakes": [
            {
                "category": "grammar",
                "severity": "medium",
                "topic_id": "passato_prossimo_auxiliary",
                "topic_name": "Ausiliari del passato prossimo",
                "original": "ho andato",
                "corrected": "sono andato",
                "explanation_tr": (
                    "Andare fiili essere ile kullanılır."
                ),
                "evidence": {
                    "message_id": "user-1",
                    "source": "transcript",
                    "quote": "ho andato",
                    "confidence": 0.95,
                },
            },
        ],
        "next_conversation_guidance_it": (
            "Parla delle attività del fine settimana."
        ),
    }


def validate(
    analyzer,
    session_id,
    analysis_data,
):
    result = ConversationAnalysis.model_validate(
        analysis_data
    )

    input_data = analyzer.prepare_input(
        session_id
    )

    return analyzer.validate_result(
        result,
        input_data,
    )


def test_prepare_input(analyzer, session_id):
    data = analyzer.prepare_input(
        session_id
    )

    assert data["session_id"] == session_id
    assert data["duration_seconds"] == 30
    assert len(data["messages"]) == 2
    assert not data["audio_available"]


def test_active_session(analyzer, storage):
    session_id = storage.create_session()

    with pytest.raises(
        ValueError,
        match="active conversation",
    ):
        analyzer.prepare_input(session_id)


def test_empty_transcript(analyzer, storage):
    session_id = storage.create_session()

    storage.finish_session(
        session_id,
        duration_seconds=10,
    )

    with pytest.raises(
        ValueError,
        match="No student messages",
    ):
        analyzer.prepare_input(session_id)


def test_valid_analysis(
    analyzer,
    session_id,
    analysis_data,
):
    result = validate(
        analyzer,
        session_id,
        analysis_data,
    )

    assert len(result.mistakes) == 1

    assert result.mistakes[0].corrected == (
        "sono andato"
    )


def test_missing_corrected_message(
    analyzer,
    session_id,
    analysis_data,
):
    analysis_data["corrected_messages"] = []

    with pytest.raises(
        AnalysisValidationError,
        match="missing",
    ):
        validate(
            analyzer,
            session_id,
            analysis_data,
        )


def test_invalid_message_id(
    analyzer,
    session_id,
    analysis_data,
):
    analysis_data["corrected_messages"][0][
        "message_id"
    ] = "unknown"

    with pytest.raises(
        AnalysisValidationError,
        match="Invalid corrected message ID",
    ):
        validate(
            analyzer,
            session_id,
            analysis_data,
        )


def test_modified_original(
    analyzer,
    session_id,
    analysis_data,
):
    analysis_data["corrected_messages"][0][
        "original"
    ] = "Ieri sono andato al supermercato."

    with pytest.raises(
        AnalysisValidationError,
        match="Original transcription modified",
    ):
        validate(
            analyzer,
            session_id,
            analysis_data,
        )


def test_duplicate_corrected_message(
    analyzer,
    session_id,
    analysis_data,
):
    analysis_data["corrected_messages"].append(
        analysis_data["corrected_messages"][0].copy()
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Duplicate corrected message",
    ):
        validate(
            analyzer,
            session_id,
            analysis_data,
        )


def test_fabricated_evidence(
    analyzer,
    session_id,
    analysis_data,
):
    analysis_data["mistakes"][0]["evidence"][
        "quote"
    ] = "sono mangiato"

    with pytest.raises(
        AnalysisValidationError,
        match="Evidence quote not found",
    ):
        validate(
            analyzer,
            session_id,
            analysis_data,
        )


def test_tutor_evidence(
    analyzer,
    session_id,
    analysis_data,
):
    analysis_data["mistakes"][0]["evidence"][
        "message_id"
    ] = "tutor-1"

    with pytest.raises(
        AnalysisValidationError,
        match="Invalid evidence message ID",
    ):
        validate(
            analyzer,
            session_id,
            analysis_data,
        )


def test_audio_evidence_without_audio(
    analyzer,
    session_id,
    analysis_data,
):
    analysis_data["mistakes"][0]["evidence"][
        "source"
    ] = "audio"

    with pytest.raises(
        AnalysisValidationError,
        match="Audio evidence is unavailable",
    ):
        validate(
            analyzer,
            session_id,
            analysis_data,
        )


def test_duplicate_mistake(
    analyzer,
    session_id,
    analysis_data,
):
    mock_analysis_response(
        analyzer,
        analysis_data,
    )

    original_record = analyzer.analyze(
        session_id
    )

    analysis_data["mistakes"].append(
        analysis_data["mistakes"][0].copy()
    )

    mock_analysis_response(
        analyzer,
        analysis_data,
    )

    duplicate_record = analyzer.analyze(
        session_id
    )

    assert duplicate_record.learning_data is not None

    original_attempts = (
        original_record.learning_data.attempts
    )

    duplicate_attempts = (
        duplicate_record.learning_data.attempts
    )

    assert len(duplicate_attempts) == len(
        original_attempts
    )

    assert {
        attempt.attempt_id
        for attempt in original_attempts
    } == {
        attempt.attempt_id
        for attempt in duplicate_attempts
    }

    assert (
        duplicate_record.learning_data.topic_statistics
        == original_record.learning_data.topic_statistics
    )


def test_pronunciation_score_without_audio(
    analyzer,
    session_id,
    analysis_data,
):
    analysis_data["assessment"]["pronunciation"][
        "score"
    ] = 75

    with pytest.raises(
        AnalysisValidationError,
        match="Pronunciation cannot be assessed",
    ):
        validate(
            analyzer,
            session_id,
            analysis_data,
        )


def test_speaking_speed_without_audio(
    analyzer,
    session_id,
    analysis_data,
):
    analysis_data["assessment"]["fluency_metrics"][
        "words_per_minute"
    ] = 120

    with pytest.raises(
        AnalysisValidationError,
        match="Speaking duration and speed",
    ):
        validate(
            analyzer,
            session_id,
            analysis_data,
        )


def test_analyze(
    analyzer,
    session_id,
    analysis_data,
):
    response = MagicMock()

    response.text = json.dumps(
        analysis_data,
        ensure_ascii=False,
    )

    response.usage_metadata.model_dump.return_value = {
        "prompt_token_count": 2500,
        "candidates_token_count": 1500,
        "total_token_count": 4000,
    }

    analyzer.client.models.generate_content.return_value = (
        response
    )

    record = analyzer.analyze(
        session_id
    )

    assert record.session_id == session_id
    assert record.model == analyzer.model
    assert not record.audio_analyzed

    assert record.usage["total_token_count"] == 4000

    assert record.result.title_it == "La giornata"

    analyzer.client.models.generate_content.assert_called_once()


def test_empty_response(
    analyzer,
    session_id,
):
    response = MagicMock()
    response.text = None

    analyzer.client.models.generate_content.return_value = (
        response
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Empty analysis response",
    ):
        analyzer.analyze(session_id)
        
@pytest.fixture
def audio_session(
    storage,
    session_id,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "analysis_audio_enabled",
        True,
    )

    path = (
        storage.get_session_path(session_id)
        / "user_audio.wav"
    )

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(
            b"\x00" * 32000 * 10
        )

    return session_id


@pytest.fixture
def audio_analysis_data(analysis_data):
    analysis_data["assessment"]["pronunciation"] = {
        "score": 70,
        "estimated_level": "B1",
        "confidence": 0.8,
        "explanation_tr": "Telaffuz değerlendirmesi.",
    }

    analysis_data["assessment"]["fluency_metrics"] = {
        "user_speaking_seconds": 9,
        "words_per_minute": 120,
        "filler_count": 2,
    }

    return analysis_data


def mock_analysis_response(analyzer, data):
    response = MagicMock()

    response.text = json.dumps(
        data,
        ensure_ascii=False,
    )

    response.usage_metadata.model_dump.return_value = {
        "prompt_token_count": 5000,
        "candidates_token_count": 2000,
        "total_token_count": 7000,
    }

    analyzer.client.models.generate_content.return_value = (
        response
    )

    return response


def test_audio_disabled(
    analyzer,
    audio_session,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "analysis_audio_enabled",
        False,
    )

    data = analyzer.prepare_input(audio_session)

    audio_info = analyzer.prepare_audio(
        audio_session,
        data,
    )

    assert audio_info is None
    assert not data["audio_available"]

    assert data["audio_unavailable_reason"] == (
        "audio_disabled"
    )


def test_missing_audio_fallback(
    analyzer,
    session_id,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "analysis_audio_enabled",
        True,
    )

    data = analyzer.prepare_input(session_id)

    audio_info = analyzer.prepare_audio(
        session_id,
        data,
    )

    assert audio_info is None
    assert not data["audio_available"]

    assert data["audio_unavailable_reason"] == (
        "audio_unavailable"
    )


def test_corrupted_audio_fallback(
    analyzer,
    storage,
    audio_session,
):
    path = (
        storage.get_session_path(audio_session)
        / "user_audio.wav"
    )

    path.write_bytes(b"invalid audio")

    data = analyzer.prepare_input(audio_session)

    audio_info = analyzer.prepare_audio(
        audio_session,
        data,
    )

    assert audio_info is None
    assert not data["audio_available"]


def test_prepare_valid_audio(
    analyzer,
    audio_session,
):
    data = analyzer.prepare_input(audio_session)

    audio_info = analyzer.prepare_audio(
        audio_session,
        data,
    )

    assert audio_info is not None
    assert data["audio_available"]

    assert data["audio_metadata"]["duration_seconds"] == 10

    assert data["audio_metadata"]["sample_rate"] == 16000


def test_speech_activity_included(
    analyzer,
    audio_session,
):
    data = analyzer.prepare_input(audio_session)

    analyzer.prepare_audio(
        audio_session,
        data,
    )

    assert data["speech_activity"]["method"] == (
        "webrtcvad"
    )

    assert data["speech_activity"]["recording_seconds"] == 10

    assert data["speech_activity"]["detected_speech_seconds"] == 0


def test_vad_failure_preserves_audio(
    analyzer,
    audio_session,
    monkeypatch,
):
    monkeypatch.setattr(
        analyzer.speech_activity,
        "analyze",
        MagicMock(
            side_effect=RuntimeError("VAD failed")
        ),
    )

    data = analyzer.prepare_input(audio_session)

    audio_info = analyzer.prepare_audio(
        audio_session,
        data,
    )

    assert audio_info is not None
    assert data["audio_available"]
    assert data["speech_activity"] == {}


def test_transcript_config(analyzer):
    config = analyzer.get_config(False)

    expected_prompt = (
        f"{get_analysis_prompt(False)}\n\n"
        f"{learning_topic_registry.get_prompt_instruction(False)}"
    )

    assert config.system_instruction == expected_prompt


def test_multimodal_config(analyzer):
    config = analyzer.get_config(True)

    expected_prompt = (
        f"{get_analysis_prompt(True)}\n\n"
        f"{learning_topic_registry.get_prompt_instruction(True)}"
    )

    assert config.system_instruction == expected_prompt


def test_transcript_analysis_prompt_version(
    analyzer,
    session_id,
    analysis_data,
):
    mock_analysis_response(
        analyzer,
        analysis_data,
    )

    record = analyzer.analyze(session_id)

    assert not record.audio_analyzed

    assert record.prompt_version == (
        get_analysis_prompt_version(False)
    )


def test_multimodal_analysis(
    analyzer,
    audio_session,
    audio_analysis_data,
):
    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    record = analyzer.analyze(audio_session)

    assert record.audio_analyzed

    assert record.prompt_version == (
        get_analysis_prompt_version(True)
    )

    assert record.result.assessment.pronunciation.score == 70

    assert record.usage["total_token_count"] == 7000

    analyzer.client.models.generate_content.assert_called_once()


def test_multimodal_request_contents(
    analyzer,
    audio_session,
    audio_analysis_data,
):
    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    analyzer.analyze(audio_session)

    kwargs = (
        analyzer.client.models.generate_content
        .call_args.kwargs
    )

    contents = kwargs["contents"]

    assert len(contents) == 2

    input_data = json.loads(contents[0].text)

    assert input_data["audio_available"]
    assert "speech_activity" in input_data

    assert contents[1].inline_data.mime_type == (
        "audio/wav"
    )

    expected_prompt = (
        f"{get_analysis_prompt(True)}\n\n"
        f"{learning_topic_registry.get_prompt_instruction(True)}"
    )

    assert kwargs["config"].system_instruction == expected_prompt


def test_local_metrics_override_response(
    analyzer,
    audio_session,
    audio_analysis_data,
    monkeypatch,
):
    monkeypatch.setattr(
        analyzer.speech_activity,
        "analyze",
        MagicMock(
            return_value={
                "detected_speech_seconds": 7.5,
                "words_per_minute": 64.5,
            }
        ),
    )

    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    record = analyzer.analyze(audio_session)

    metrics = record.result.assessment.fluency_metrics

    assert metrics.user_speaking_seconds == 7.5
    assert metrics.words_per_minute == 64.5
    assert metrics.filler_count == 2


def test_vad_failure_metrics_are_null(
    analyzer,
    audio_session,
    audio_analysis_data,
    monkeypatch,
):
    monkeypatch.setattr(
        analyzer.speech_activity,
        "analyze",
        MagicMock(
            side_effect=RuntimeError("VAD failed")
        ),
    )

    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    record = analyzer.analyze(audio_session)

    metrics = record.result.assessment.fluency_metrics

    assert record.audio_analyzed
    assert metrics.user_speaking_seconds is None
    assert metrics.words_per_minute is None


def test_multimodal_original_transcript_preserved(
    analyzer,
    audio_session,
    audio_analysis_data,
):
    audio_analysis_data["corrected_messages"][0][
        "original"
    ] = "Modified transcript"

    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Original transcription modified",
    ):
        analyzer.analyze(audio_session)


def test_multimodal_duplicate_mistake_deduplicated(
    analyzer,
    audio_session,
    audio_analysis_data,
):
    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    original_record = analyzer.analyze(
        audio_session
    )

    audio_analysis_data["mistakes"].append(
        audio_analysis_data["mistakes"][0].copy()
    )

    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    duplicate_record = analyzer.analyze(
        audio_session
    )

    assert duplicate_record.learning_data is not None

    assert duplicate_record.audio_analyzed

    original_attempts = (
        original_record.learning_data.attempts
    )

    duplicate_attempts = (
        duplicate_record.learning_data.attempts
    )

    assert len(duplicate_attempts) == len(
        original_attempts
    )

    assert {
        attempt.attempt_id
        for attempt in original_attempts
    } == {
        attempt.attempt_id
        for attempt in duplicate_attempts
    }

    assert (
        duplicate_record.learning_data.topic_statistics
        == original_record.learning_data.topic_statistics
    )


def test_invalid_audio_evidence_is_retryable_error(
    analyzer,
    audio_session,
    audio_analysis_data,
):
    mistake = audio_analysis_data["mistakes"][0]

    mistake["category"] = "pronunciation"

    mistake["evidence"].update({
        "source": "both",
        "audio_start_seconds": 2,
        "audio_end_seconds": 3,
        "confidence": 0.5,
    })

    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    with pytest.raises(
        AnalysisValidationError,
        match="confidence is too low",
    ):
        analyzer.analyze(audio_session)


def test_valid_pronunciation_mistake(
    analyzer,
    audio_session,
    audio_analysis_data,
):
    mistake = audio_analysis_data["mistakes"][0]

    mistake["category"] = "pronunciation"

    mistake["topic_id"] = (
        "pronunciation_word_stress"
    )

    mistake["evidence"].update({
        "source": "both",
        "audio_start_seconds": 2,
        "audio_end_seconds": 3,
        "confidence": 0.9,
    })

    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    record = analyzer.analyze(audio_session)

    assert record.audio_analyzed

    assert record.result.mistakes[0].category.value == (
        "pronunciation"
    )


def test_audio_timestamp_outside_recording(
    analyzer,
    audio_session,
    audio_analysis_data,
):
    audio_analysis_data["mistakes"][0]["evidence"].update({
        "source": "both",
        "audio_start_seconds": 8,
        "audio_end_seconds": 15,
    })

    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    with pytest.raises(
        AnalysisValidationError,
        match="exceeds recording duration",
    ):
        analyzer.analyze(audio_session)


def test_audio_transfer_error(
    analyzer,
    audio_session,
    monkeypatch,
):
    monkeypatch.setattr(
        analyzer.audio_transfer,
        "prepare_audio",
        MagicMock(
            side_effect=AudioTransferError(
                "Audio processing failed"
            )
        ),
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Audio transfer failed",
    ):
        analyzer.analyze(audio_session)

    analyzer.client.models.generate_content.assert_not_called()


def test_multimodal_files_api_cleanup(
    analyzer,
    audio_session,
    audio_analysis_data,
):
    analyzer.audio_transfer.inline_max_bytes = 100

    uploaded_file = types.File(
        name="files/test-audio",
        uri="https://example.com/files/test-audio",
        mime_type="audio/wav",
        state=types.FileState.ACTIVE,
    )

    analyzer.client.files.upload.return_value = (
        uploaded_file
    )

    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    record = analyzer.analyze(audio_session)

    assert record.audio_analyzed

    analyzer.client.files.upload.assert_called_once()

    analyzer.client.files.delete.assert_called_once_with(
        name=uploaded_file.name,
    )


def test_multimodal_request_failure_no_extra_request(
    analyzer,
    audio_session,
):
    analyzer.client.models.generate_content.side_effect = (
        TimeoutError("Request timed out")
    )

    with pytest.raises(TimeoutError):
        analyzer.analyze(audio_session)

    analyzer.client.models.generate_content.assert_called_once()


def test_multimodal_empty_response(
    analyzer,
    audio_session,
):
    response = MagicMock()
    response.text = None

    analyzer.client.models.generate_content.return_value = (
        response
    )

    with pytest.raises(
        AnalysisValidationError,
        match="Empty analysis response",
    ):
        analyzer.analyze(audio_session)
        
def test_analysis_includes_learning_data(
    analyzer,
    audio_session,
    audio_analysis_data,
):
    mock_analysis_response(
        analyzer,
        audio_analysis_data,
    )

    record = analyzer.analyze(
        audio_session
    )

    assert record.schema_version == "1.2"

    assert record.learning_data is not None

    assert record.learning_data.version == "1.1"

    assert isinstance(
        record.learning_data.attempts,
        list,
    )

    assert isinstance(
        record.learning_data.corrections,
        list,
    )

    assert isinstance(
        record.learning_data.topic_statistics,
        list,
    )