import wave

from unittest.mock import MagicMock

import pytest

from backend.services.audio_preparation import (
    AudioPreparation,
)
from backend.services.session_storage import (
    SessionStorage,
)
from backend.services.speech_activity import (
    SpeechActivity,
    SpeechSegment,
)


@pytest.fixture
def storage(tmp_path):
    return SessionStorage(
        tmp_path / "sessions"
    )


@pytest.fixture
def session_id(storage):
    session_id = storage.create_session()

    storage.finish_session(
        session_id,
        duration_seconds=10,
    )

    storage.save_transcript(
        session_id,
        [
            {
                "message_id": "user-1",
                "speaker": "user",
                "text": "Oggi sono andato al supermercato.",
            },
            {
                "message_id": "tutor-1",
                "speaker": "assistant",
                "text": "Che cosa hai comprato?",
            },
        ],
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
            b"\x00" * 16000 * 2 * 10
        )

    return session_id


@pytest.fixture
def activity(storage):
    return SpeechActivity(
        preparation=AudioPreparation(storage),
        storage=storage,
    )


@pytest.fixture
def mocked_activity(storage):
    vad = MagicMock()

    vad.is_speech.return_value = True

    service = SpeechActivity(
        preparation=AudioPreparation(storage),
        storage=storage,
        vad_factory=MagicMock(
            return_value=vad
        ),
    )

    return service, vad


def test_segment_duration():
    segment = SpeechSegment(1, 3.5)

    assert segment.duration_seconds == 2.5


def test_segment_serialization():
    segment = SpeechSegment(1, 3.5)

    assert segment.to_dict() == {
        "start_seconds": 1,
        "end_seconds": 3.5,
        "duration_seconds": 2.5,
    }


def test_empty_segments(activity):
    assert activity.merge_segments([]) == []


def test_merge_close_segments(activity):
    segments = [
        SpeechSegment(0, 1),
        SpeechSegment(1.1, 2),
    ]

    result = activity.merge_segments(
        segments
    )

    assert result == [
        SpeechSegment(0, 2)
    ]


def test_merge_boundary(activity):
    segments = [
        SpeechSegment(0, 1),
        SpeechSegment(1.2, 2),
    ]

    assert activity.merge_segments(
        segments
    ) == [
        SpeechSegment(0, 2)
    ]


def test_separate_distant_segments(activity):
    segments = [
        SpeechSegment(0, 1),
        SpeechSegment(2, 3),
    ]

    assert activity.merge_segments(
        segments
    ) == segments


def test_short_segment_removed(activity):
    segments = [
        SpeechSegment(0, 0.04),
        SpeechSegment(1, 2),
    ]

    assert activity.merge_segments(
        segments
    ) == [
        SpeechSegment(1, 2)
    ]


def test_minimum_duration_boundary(activity):
    segments = [
        SpeechSegment(1, 1.1)
    ]

    assert activity.merge_segments(
        segments
    ) == segments


def test_count_student_words_only(activity):
    messages = [
        {
            "speaker": "user",
            "text": "Oggi sono molto stanco.",
        },
        {
            "speaker": "assistant",
            "text": "Come mai?",
        },
    ]

    assert activity.count_words(messages) == 4


def test_count_italian_apostrophes(activity):
    messages = [
        {
            "speaker": "user",
            "text": "L'app è un'ottima idea.",
        }
    ]

    assert activity.count_words(messages) == 4


def test_count_accented_words(activity):
    messages = [
        {
            "speaker": "user",
            "text": "Perché è così difficile?",
        }
    ]

    assert activity.count_words(messages) == 4


def test_count_empty_transcript(activity):
    assert activity.count_words([]) == 0


def test_real_vad_silence(
    activity,
    session_id,
):
    result = activity.analyze(session_id)

    assert result["recording_seconds"] == 10
    assert result["detected_speech_seconds"] == 0
    assert result["non_speech_seconds"] == 10
    assert result["speech_ratio"] == 0
    assert result["segment_count"] == 0
    assert result["words_per_minute"] is None


def test_continuous_speech(
    mocked_activity,
    session_id,
):
    activity, vad = mocked_activity

    result = activity.analyze(session_id)

    assert result["detected_speech_seconds"] == 10
    assert result["speech_segment_seconds"] == 10
    assert result["non_speech_seconds"] == 0
    assert result["speech_ratio"] == 1
    assert result["segment_count"] == 1

    assert vad.is_speech.call_count == 500


def test_words_per_minute(
    mocked_activity,
    session_id,
):
    activity, _ = mocked_activity

    result = activity.analyze(session_id)

    assert result["word_count"] == 5
    assert result["words_per_minute"] == 30


def test_partial_speech(
    mocked_activity,
    session_id,
):
    activity, vad = mocked_activity

    vad.is_speech.side_effect = (
        [False] * 100
        + [True] * 300
        + [False] * 100
    )

    result = activity.analyze(session_id)

    assert result["detected_speech_seconds"] == 6
    assert result["non_speech_seconds"] == 4
    assert result["speech_ratio"] == 0.6

    assert result["segments"] == [
        {
            "start_seconds": 2,
            "end_seconds": 8,
            "duration_seconds": 6,
        }
    ]


def test_multiple_speech_segments(
    mocked_activity,
    session_id,
):
    activity, vad = mocked_activity

    vad.is_speech.side_effect = (
        [True] * 100
        + [False] * 100
        + [True] * 100
        + [False] * 200
    )

    result = activity.analyze(session_id)

    assert result["segment_count"] == 2
    assert result["detected_speech_seconds"] == 4


def test_insufficient_speech_for_wpm(
    mocked_activity,
    session_id,
):
    activity, vad = mocked_activity

    vad.is_speech.side_effect = (
        [True] * 100
        + [False] * 400
    )

    result = activity.analyze(session_id)

    assert result["detected_speech_seconds"] == 2
    assert result["words_per_minute"] is None


def test_vad_recreated_for_each_session(
    mocked_activity,
    session_id,
):
    activity, _ = mocked_activity

    activity.analyze(session_id)
    activity.analyze(session_id)

    assert activity.vad_factory.call_count == 2


def test_audio_not_modified(
    activity,
    storage,
    session_id,
):
    path = (
        storage.get_session_path(session_id)
        / "user_audio.wav"
    )

    original = path.read_bytes()

    activity.analyze(session_id)

    assert path.read_bytes() == original