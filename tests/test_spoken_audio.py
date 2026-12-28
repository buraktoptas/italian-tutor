import wave

import pytest

from backend.services.speech_activity import (
    SpeechActivity,
)
from backend.services.spoken_audio import (
    SpokenAudioError,
    SpokenAudioPreparation,
)


class FakeVad:
    def is_speech(
        self,
        frame,
        sample_rate,
    ):
        return any(frame)


@pytest.fixture
def service():
    activity = SpeechActivity(
        vad_factory=lambda _: FakeVad(),
    )

    return SpokenAudioPreparation(
        activity=activity,
    )


def create_wav(
    path,
    duration=1,
    sample_rate=16000,
    channels=1,
    sample_width=2,
    speech_seconds=None,
):
    if speech_seconds is None:
        speech_seconds = duration

    frame_count = int(
        duration * sample_rate
    )

    speech_frames = min(
        frame_count,
        int(speech_seconds * sample_rate),
    )

    silent_frames = (
        frame_count - speech_frames
    )

    sample = b"\x01" + bytes(
        sample_width - 1
    )

    speech_data = (
        sample
        * channels
        * speech_frames
    )

    silence_data = bytes(
        silent_frames
        * channels
        * sample_width
    )

    with wave.open(
        str(path),
        "wb",
    ) as audio:
        audio.setnchannels(channels)

        audio.setsampwidth(sample_width)

        audio.setframerate(sample_rate)

        audio.writeframes(
            speech_data + silence_data
        )

    return path


@pytest.mark.parametrize(
    "exercise_type,limit",
    [
        ("pronunciation", 15),
        ("shadowing", 30),
        ("oral_response", 60),
    ],
)
def test_duration_limits(
    service,
    exercise_type,
    limit,
):
    assert (
        service.get_duration_limit(
            exercise_type
        )
        == limit
    )


def test_size_limit(service):
    assert (
        service.get_size_limit(
            "pronunciation"
        )
        == 15 * 32000 + 65536
    )


def test_invalid_exercise_type(service):
    with pytest.raises(
        SpokenAudioError,
        match="Unsupported",
    ):
        service.get_duration_limit(
            "unknown"
        )


@pytest.mark.parametrize(
    "exercise_type",
    [
        "pronunciation",
        "shadowing",
        "oral_response",
    ],
)
def test_valid_recording(
    service,
    tmp_path,
    exercise_type,
):
    path = create_wav(
        tmp_path / "answer.wav"
    )

    result = service.prepare(
        path,
        exercise_type,
    )

    assert result.exercise_type == exercise_type

    assert result.duration_seconds == 1

    assert (
        result.detected_speech_seconds
        == pytest.approx(1)
    )

    assert result.speech_ratio == pytest.approx(1)

    assert result.segment_count == 1


def test_missing_recording(
    service,
    tmp_path,
):
    with pytest.raises(
        SpokenAudioError,
        match="Audio file not found",
    ):
        service.prepare(
            tmp_path / "missing.wav",
            "pronunciation",
        )


def test_invalid_wav(
    service,
    tmp_path,
):
    path = tmp_path / "invalid.wav"

    path.write_bytes(
        b"invalid audio"
    )

    with pytest.raises(
        SpokenAudioError,
        match="Invalid WAV",
    ):
        service.prepare(
            path,
            "pronunciation",
        )


@pytest.mark.parametrize(
    "sample_rate,channels,sample_width",
    [
        (44100, 1, 2),
        (16000, 2, 2),
        (16000, 1, 1),
    ],
)
def test_unsupported_audio_format(
    service,
    tmp_path,
    sample_rate,
    channels,
    sample_width,
):
    path = create_wav(
        tmp_path / "audio.wav",
        sample_rate=sample_rate,
        channels=channels,
        sample_width=sample_width,
    )

    with pytest.raises(
        SpokenAudioError
    ):
        service.prepare(
            path,
            "pronunciation",
        )


def test_empty_recording(
    service,
    tmp_path,
):
    path = create_wav(
        tmp_path / "empty.wav",
        duration=0,
    )

    with pytest.raises(
        SpokenAudioError,
        match="empty",
    ):
        service.prepare(
            path,
            "pronunciation",
        )


def test_recording_too_short(
    service,
    tmp_path,
):
    path = create_wav(
        tmp_path / "short.wav",
        duration=0.04,
    )

    with pytest.raises(
        SpokenAudioError,
        match="too short",
    ):
        service.prepare(
            path,
            "pronunciation",
        )


@pytest.mark.parametrize(
    "exercise_type,duration",
    [
        ("pronunciation", 16),
        ("shadowing", 31),
        ("oral_response", 61),
    ],
)
def test_recording_exceeds_duration_limit(
    service,
    tmp_path,
    exercise_type,
    duration,
):
    path = create_wav(
        tmp_path / "long.wav",
        duration=duration,
    )

    with pytest.raises(
        SpokenAudioError,
        match="exceeds",
    ):
        service.prepare(
            path,
            exercise_type,
        )


def test_file_too_large(
    service,
    tmp_path,
):
    path = tmp_path / "large.wav"

    with path.open("wb") as file:
        file.truncate(
            service.get_size_limit(
                "pronunciation"
            ) + 1
        )

    with pytest.raises(
        SpokenAudioError,
        match="too large",
    ):
        service.prepare(
            path,
            "pronunciation",
        )


def test_silent_recording(
    service,
    tmp_path,
):
    path = create_wav(
        tmp_path / "silence.wav",
        duration=2,
        speech_seconds=0,
    )

    with pytest.raises(
        SpokenAudioError,
        match="Insufficient speech",
    ):
        service.prepare(
            path,
            "pronunciation",
        )


def test_insufficient_speech(
    service,
    tmp_path,
):
    path = create_wav(
        tmp_path / "brief.wav",
        duration=1,
        speech_seconds=0.04,
    )

    with pytest.raises(
        SpokenAudioError,
        match="Insufficient speech",
    ):
        service.prepare(
            path,
            "pronunciation",
        )


def test_short_word_accepted(
    service,
    tmp_path,
):
    path = create_wav(
        tmp_path / "word.wav",
        duration=0.5,
        speech_seconds=0.2,
    )

    result = service.prepare(
        path,
        "pronunciation",
    )

    assert (
        result.detected_speech_seconds
        == pytest.approx(0.2)
    )


def test_speech_ratio(
    service,
    tmp_path,
):
    path = create_wav(
        tmp_path / "answer.wav",
        duration=2,
        speech_seconds=1,
    )

    result = service.prepare(
        path,
        "oral_response",
    )

    assert result.duration_seconds == 2

    assert (
        result.detected_speech_seconds
        == pytest.approx(1)
    )

    assert result.speech_ratio == pytest.approx(
        0.5
    )


def test_audio_information(
    service,
    tmp_path,
):
    path = create_wav(
        tmp_path / "answer.wav"
    )

    result = service.prepare(
        path,
        "shadowing",
    ).to_dict()

    assert result["mime_type"] == "audio/wav"

    assert result["sample_rate"] == 16000

    assert result["channels"] == 1

    assert result["sample_width"] == 2

    assert result["exercise_type"] == "shadowing"

    assert result["segment_count"] == 1

    assert result["segments"][0] == {
        "start_seconds": 0.0,
        "end_seconds": 1.0,
        "duration_seconds": 1.0,
    }


def test_original_audio_preserved(
    service,
    tmp_path,
):
    path = create_wav(
        tmp_path / "original.wav"
    )

    original = path.read_bytes()

    service.prepare(
        path,
        "pronunciation",
    )

    assert path.read_bytes() == original


def test_real_vad_rejects_silence(
    tmp_path,
):
    service = SpokenAudioPreparation()

    path = create_wav(
        tmp_path / "silence.wav",
        duration=2,
        speech_seconds=0,
    )

    with pytest.raises(
        SpokenAudioError,
        match="Insufficient speech",
    ):
        service.prepare(
            path,
            "pronunciation",
        )