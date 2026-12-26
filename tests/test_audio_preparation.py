import wave

import pytest

from backend.services.audio_preparation import (
    AudioInfo,
    AudioPreparation,
    AudioPreparationError,
)
from backend.services.session_storage import SessionStorage


@pytest.fixture
def storage(tmp_path):
    return SessionStorage(
        tmp_path / "sessions"
    )


@pytest.fixture
def preparation(storage):
    return AudioPreparation(storage)


@pytest.fixture
def session_id(storage):
    session_id = storage.create_session()

    storage.finish_session(
        session_id,
        duration_seconds=2,
    )

    return session_id


def create_audio(
    path,
    duration=2,
    sample_rate=16000,
    channels=1,
    sample_width=2,
):
    frame_count = int(
        duration * sample_rate
    )

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(sample_width)
        audio.setframerate(sample_rate)

        audio.writeframes(
            b"\x00"
            * frame_count
            * channels
            * sample_width
        )

    return path


def test_get_audio_path(
    preparation,
    storage,
    session_id,
):
    path = preparation.get_audio_path(
        session_id
    )

    assert path == (
        storage.get_session_path(session_id)
        / "user_audio.wav"
    )


def test_valid_audio(preparation, tmp_path):
    path = create_audio(
        tmp_path / "audio.wav"
    )

    info = preparation.inspect_audio(path)

    assert isinstance(info, AudioInfo)
    assert info.sample_rate == 16000
    assert info.channels == 1
    assert info.sample_width == 2
    assert info.mime_type == "audio/wav"


def test_audio_duration(preparation, tmp_path):
    path = create_audio(
        tmp_path / "audio.wav",
        duration=3.5,
    )

    info = preparation.inspect_audio(path)

    assert info.duration_seconds == 3.5


def test_audio_frame_count(preparation, tmp_path):
    path = create_audio(
        tmp_path / "audio.wav",
        duration=2,
    )

    info = preparation.inspect_audio(path)

    assert info.frame_count == 32000


def test_audio_file_size(preparation, tmp_path):
    path = create_audio(
        tmp_path / "audio.wav"
    )

    info = preparation.inspect_audio(path)

    assert info.file_size_bytes == path.stat().st_size

    assert info.file_size_mb == (
        path.stat().st_size / 1_000_000
    )


def test_missing_audio(preparation, tmp_path):
    with pytest.raises(
        AudioPreparationError,
        match="not found",
    ):
        preparation.inspect_audio(
            tmp_path / "missing.wav"
        )


def test_invalid_wav(preparation, tmp_path):
    path = tmp_path / "invalid.wav"

    path.write_bytes(b"Invalid WAV data")

    with pytest.raises(
        AudioPreparationError,
        match="Invalid WAV",
    ):
        preparation.inspect_audio(path)


def test_empty_audio(preparation, tmp_path):
    path = create_audio(
        tmp_path / "empty.wav",
        duration=0,
    )

    with pytest.raises(
        AudioPreparationError,
        match="empty",
    ):
        preparation.inspect_audio(path)


def test_invalid_sample_rate(preparation, tmp_path):
    path = create_audio(
        tmp_path / "audio.wav",
        sample_rate=24000,
    )

    with pytest.raises(
        AudioPreparationError,
        match="16000 Hz",
    ):
        preparation.inspect_audio(path)


def test_stereo_audio_rejected(preparation, tmp_path):
    path = create_audio(
        tmp_path / "audio.wav",
        channels=2,
    )

    with pytest.raises(
        AudioPreparationError,
        match="mono",
    ):
        preparation.inspect_audio(path)


def test_invalid_sample_width(preparation, tmp_path):
    path = create_audio(
        tmp_path / "audio.wav",
        sample_width=1,
    )

    with pytest.raises(
        AudioPreparationError,
        match="16-bit",
    ):
        preparation.inspect_audio(path)


def test_incomplete_audio(preparation, tmp_path):
    path = create_audio(
        tmp_path / "audio.wav"
    )

    data = path.read_bytes()

    path.write_bytes(data[:-1000])

    with pytest.raises(
        AudioPreparationError,
        match="Incomplete audio",
    ):
        preparation.inspect_audio(path)


def test_prepare_session_audio(
    preparation,
    session_id,
):
    path = preparation.get_audio_path(
        session_id
    )

    create_audio(path)

    info = preparation.prepare(session_id)

    assert info.duration_seconds == 2


def test_active_session_rejected(
    preparation,
    storage,
):
    session_id = storage.create_session()

    with pytest.raises(
        AudioPreparationError,
        match="active session",
    ):
        preparation.prepare(session_id)


def test_audio_available(
    preparation,
    session_id,
):
    create_audio(
        preparation.get_audio_path(session_id)
    )

    assert preparation.is_available(session_id)


def test_audio_not_available(
    preparation,
    session_id,
):
    assert not preparation.is_available(
        session_id
    )


def test_audio_info_serialization(
    preparation,
    tmp_path,
):
    path = create_audio(
        tmp_path / "audio.wav"
    )

    info = preparation.inspect_audio(path)

    result = info.to_dict()

    assert result["sample_rate"] == 16000
    assert result["duration_seconds"] == 2
    assert result["mime_type"] == "audio/wav"
    assert "path" not in result


def test_original_audio_preserved(
    preparation,
    tmp_path,
):
    path = create_audio(
        tmp_path / "audio.wav"
    )

    original = path.read_bytes()

    preparation.inspect_audio(path)

    assert path.read_bytes() == original