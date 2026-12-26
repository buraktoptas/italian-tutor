import wave

import pytest

from backend.services.session_recorder import SessionRecorder


def test_create_audio_files(tmp_path):
    recorder = SessionRecorder(tmp_path)

    recorder.start()
    recorder.stop()

    assert (tmp_path / "user_audio.wav").exists()
    assert (tmp_path / "tutor_audio.wav").exists()


def test_user_audio_format(tmp_path):
    recorder = SessionRecorder(tmp_path)

    recorder.start()
    recorder.write_user_audio(b"\x00\x00" * 16000)
    recorder.stop()

    with wave.open(
        str(tmp_path / "user_audio.wav"),
        "rb",
    ) as audio:
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2
        assert audio.getframerate() == 16000
        assert audio.getnframes() == 16000


def test_tutor_audio_format(tmp_path):
    recorder = SessionRecorder(tmp_path)

    recorder.start()
    recorder.write_tutor_audio(b"\x00\x00" * 24000)
    recorder.stop()

    with wave.open(
        str(tmp_path / "tutor_audio.wav"),
        "rb",
    ) as audio:
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2
        assert audio.getframerate() == 24000
        assert audio.getnframes() == 24000


def test_audio_duration(tmp_path):
    recorder = SessionRecorder(tmp_path)

    recorder.start()

    recorder.write_user_audio(b"\x00\x00" * 32000)
    recorder.write_tutor_audio(b"\x00\x00" * 24000)

    stats = recorder.stop()

    assert stats["user_audio_seconds"] == 2.0
    assert stats["tutor_audio_seconds"] == 1.0

    assert stats["user_audio_bytes"] == 64000
    assert stats["tutor_audio_bytes"] == 48000


def test_multiple_audio_chunks(tmp_path):
    recorder = SessionRecorder(tmp_path)

    recorder.start()

    for _ in range(50):
        recorder.write_user_audio(
            b"\x00\x00" * 320
        )

    stats = recorder.stop()

    assert stats["user_audio_seconds"] == 1.0
    assert stats["user_audio_bytes"] == 32000


def test_audio_content_preserved(tmp_path):
    recorder = SessionRecorder(tmp_path)

    original_audio = b"\x01\x00\x02\x00\x03\x00"

    recorder.start()
    recorder.write_user_audio(original_audio)
    recorder.stop()

    with wave.open(
        str(tmp_path / "user_audio.wav"),
        "rb",
    ) as audio:
        saved_audio = audio.readframes(
            audio.getnframes()
        )

    assert saved_audio == original_audio


def test_invalid_pcm_length(tmp_path):
    recorder = SessionRecorder(tmp_path)

    recorder.start()

    try:
        with pytest.raises(ValueError):
            recorder.write_user_audio(b"\x00")

        with pytest.raises(ValueError):
            recorder.write_tutor_audio(b"\x00")

    finally:
        recorder.stop()


def test_write_before_start(tmp_path):
    recorder = SessionRecorder(tmp_path)

    with pytest.raises(RuntimeError):
        recorder.write_user_audio(b"\x00\x00")

    with pytest.raises(RuntimeError):
        recorder.write_tutor_audio(b"\x00\x00")


def test_elapsed_seconds(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.services.session_recorder.time.monotonic",
        lambda: 100.0,
    )

    recorder = SessionRecorder(tmp_path)
    recorder.start()

    monkeypatch.setattr(
        "backend.services.session_recorder.time.monotonic",
        lambda: 115.5,
    )

    assert recorder.elapsed_seconds() == 15.5

    recorder.stop()


def test_stop_twice(tmp_path):
    recorder = SessionRecorder(tmp_path)

    recorder.start()
    recorder.write_user_audio(b"\x00\x00" * 16000)

    first_stats = recorder.stop()
    second_stats = recorder.stop()

    assert first_stats == second_stats