import json
import wave

from uuid import uuid4

import pytest

from pydantic import ValidationError

from backend.models.spoken_exercise import (
    SpokenExerciseTask,
    SpokenExerciseType,
    SpokenRecording,
)
from backend.services.speech_activity import (
    SpeechActivity,
)
from backend.services.spoken_audio import (
    SpokenAudioError,
    SpokenAudioPreparation,
)
from backend.services.spoken_exercise_storage import (
    SpokenExerciseStorage,
)


class FakeVad:
    def is_speech(
        self,
        frame,
        sample_rate,
    ):
        return any(frame)


@pytest.fixture
def storage(tmp_path):
    preparation = SpokenAudioPreparation(
        activity=SpeechActivity(
            vad_factory=lambda _: FakeVad(),
        )
    )

    return SpokenExerciseStorage(
        base_dir=tmp_path / "attempts",
        preparation=preparation,
    )


@pytest.fixture
def audio_path(tmp_path):
    path = tmp_path / "answer.wav"

    with wave.open(
        str(path),
        "wb",
    ) as audio:
        audio.setnchannels(1)

        audio.setsampwidth(2)

        audio.setframerate(16000)

        audio.writeframes(
            b"\x01\x00" * 16000
        )

    return path


@pytest.fixture
def pronunciation_task():
    return SpokenExerciseTask(
        exercise_type="pronunciation",
        prompt_it="Ripeti la parola.",
        instruction_tr="Kelimeyi tekrar et.",
        reference_text_it="sbagliare",
    )


@pytest.fixture
def shadowing_task():
    return SpokenExerciseTask(
        exercise_type="shadowing",
        prompt_it="Ascolta e ripeti.",
        instruction_tr="Dinle ve tekrar et.",
        reference_text_it=(
            "Non avere paura di sbagliare."
        ),
    )


@pytest.fixture
def oral_task():
    return SpokenExerciseTask(
        exercise_type="oral_response",
        prompt_it="Come passi il tempo libero?",
        instruction_tr=(
            "Soruyu İtalyanca sesli cevapla."
        ),
    )


@pytest.mark.parametrize(
    "exercise_type",
    [
        "pronunciation",
        "shadowing",
    ],
)
def test_reference_text_required(
    exercise_type,
):
    with pytest.raises(
        ValidationError,
        match="Reference text is required",
    ):
        SpokenExerciseTask(
            exercise_type=exercise_type,
            prompt_it="Ripeti.",
            instruction_tr="Tekrar et.",
        )


def test_oral_response_without_reference(
    oral_task,
):
    assert (
        oral_task.reference_text_it
        is None
    )


def test_oral_response_with_reference_rejected():
    with pytest.raises(
        ValidationError,
    ):
        SpokenExerciseTask(
            exercise_type="oral_response",
            prompt_it="Come stai?",
            instruction_tr="Sesli cevapla.",
            reference_text_it="Sto bene.",
        )


def test_blank_reference_rejected():
    with pytest.raises(
        ValidationError,
    ):
        SpokenExerciseTask(
            exercise_type="pronunciation",
            prompt_it="Ripeti.",
            instruction_tr="Tekrar et.",
            reference_text_it="   ",
        )


def test_invalid_recording_duration():
    with pytest.raises(
        ValidationError,
        match="Speech duration exceeds",
    ):
        SpokenRecording(
            duration_seconds=1,
            detected_speech_seconds=2,
            file_size_bytes=32000,
            segment_count=1,
        )


def test_recording_speech_ratio():
    recording = SpokenRecording(
        duration_seconds=2,
        detected_speech_seconds=1,
        file_size_bytes=64000,
        segment_count=1,
    )

    assert recording.speech_ratio == 0.5


def test_create_attempt(
    storage,
    pronunciation_task,
    audio_path,
):
    attempt = storage.create_attempt(
        pronunciation_task,
        audio_path,
    )

    assert attempt.attempt_id

    assert (
        attempt.task.exercise_type
        == SpokenExerciseType.PRONUNCIATION
    )

    assert (
        attempt.task.reference_text_it
        == "sbagliare"
    )

    assert (
        attempt.recording.duration_seconds
        == 1
    )


def test_attempt_files_created(
    storage,
    pronunciation_task,
    audio_path,
):
    attempt = storage.create_attempt(
        pronunciation_task,
        audio_path,
    )

    directory = (
        storage.get_attempt_path(
            attempt.attempt_id
        )
    )

    assert (
        directory / "attempt.json"
    ).is_file()

    assert (
        directory / "user_audio.wav"
    ).is_file()


def test_recording_content_preserved(
    storage,
    pronunciation_task,
    audio_path,
):
    attempt = storage.create_attempt(
        pronunciation_task,
        audio_path,
    )

    stored_audio = storage.get_audio_path(
        attempt.attempt_id
    )

    assert (
        stored_audio.read_bytes()
        == audio_path.read_bytes()
    )


def test_get_attempt(
    storage,
    pronunciation_task,
    audio_path,
):
    attempt = storage.create_attempt(
        pronunciation_task,
        audio_path,
    )

    saved = storage.get_attempt(
        attempt.attempt_id
    )

    assert saved == attempt


def test_unique_attempt_ids(
    storage,
    pronunciation_task,
    audio_path,
):
    first = storage.create_attempt(
        pronunciation_task,
        audio_path,
    )

    second = storage.create_attempt(
        pronunciation_task,
        audio_path,
    )

    assert (
        first.attempt_id
        != second.attempt_id
    )

    assert len(
        storage.list_attempts()
    ) == 2


def test_empty_attempts(storage):
    assert storage.list_attempts() == []


def test_list_attempts(
    storage,
    pronunciation_task,
    shadowing_task,
    oral_task,
    audio_path,
):
    for task in [
        pronunciation_task,
        shadowing_task,
        oral_task,
    ]:
        storage.create_attempt(
            task,
            audio_path,
        )

    assert len(
        storage.list_attempts()
    ) == 3


def test_filter_attempts(
    storage,
    pronunciation_task,
    shadowing_task,
    audio_path,
):
    storage.create_attempt(
        pronunciation_task,
        audio_path,
    )

    storage.create_attempt(
        shadowing_task,
        audio_path,
    )

    attempts = storage.list_attempts(
        exercise_type="pronunciation"
    )

    assert len(attempts) == 1

    assert (
        attempts[0].task.exercise_type
        == SpokenExerciseType.PRONUNCIATION
    )


@pytest.mark.parametrize(
    "attempt_id",
    [
        "../outside",
        "invalid",
        "",
        None,
    ],
)
def test_invalid_attempt_id(
    storage,
    attempt_id,
):
    with pytest.raises(
        ValueError,
        match="Invalid spoken attempt ID",
    ):
        storage.get_attempt(
            attempt_id
        )


def test_missing_attempt(storage):
    with pytest.raises(
        ValueError,
        match="Spoken attempt not found",
    ):
        storage.get_attempt(
            str(uuid4())
        )


def test_missing_audio(
    storage,
    pronunciation_task,
    tmp_path,
):
    with pytest.raises(
        SpokenAudioError,
        match="Audio file not found",
    ):
        storage.create_attempt(
            pronunciation_task,
            tmp_path / "missing.wav",
        )

    assert storage.list_attempts() == []


def test_invalid_audio_not_saved(
    storage,
    pronunciation_task,
    tmp_path,
):
    path = tmp_path / "invalid.wav"

    path.write_bytes(
        b"invalid audio"
    )

    with pytest.raises(
        SpokenAudioError,
    ):
        storage.create_attempt(
            pronunciation_task,
            path,
        )

    assert storage.list_attempts() == []

    assert list(
        storage.base_dir.iterdir()
    ) == []


def test_silent_audio_not_saved(
    storage,
    pronunciation_task,
    tmp_path,
):
    path = tmp_path / "silence.wav"

    with wave.open(
        str(path),
        "wb",
    ) as audio:
        audio.setnchannels(1)

        audio.setsampwidth(2)

        audio.setframerate(16000)

        audio.writeframes(
            bytes(32000)
        )

    with pytest.raises(
        SpokenAudioError,
        match="Insufficient speech",
    ):
        storage.create_attempt(
            pronunciation_task,
            path,
        )

    assert storage.list_attempts() == []


def test_stored_attempt_mismatch(
    storage,
    pronunciation_task,
    audio_path,
):
    attempt = storage.create_attempt(
        pronunciation_task,
        audio_path,
    )

    path = (
        storage.get_attempt_path(
            attempt.attempt_id
        )
        / "attempt.json"
    )

    data = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    data["attempt_id"] = str(uuid4())

    path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Stored spoken attempt mismatch",
    ):
        storage.get_attempt(
            attempt.attempt_id
        )


def test_pending_directory_ignored(
    storage,
):
    directory = (
        storage.base_dir
        / ".pending-test"
    )

    directory.mkdir()

    (directory / "attempt.json").write_text(
        "invalid",
        encoding="utf-8",
    )

    assert storage.list_attempts() == []


def test_persistence(
    storage,
    pronunciation_task,
    audio_path,
):
    attempt = storage.create_attempt(
        pronunciation_task,
        audio_path,
    )

    new_storage = SpokenExerciseStorage(
        base_dir=storage.base_dir,
    )

    assert (
        new_storage.get_attempt(
            attempt.attempt_id
        )
        == attempt
    )