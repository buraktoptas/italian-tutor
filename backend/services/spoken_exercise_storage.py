import shutil

from datetime import datetime, timezone
from pathlib import Path
from tempfile import mkdtemp
from uuid import UUID, uuid4

from ..models.spoken_exercise import (
    SpokenExerciseAttempt,
    SpokenExerciseTask,
    SpokenRecording,
)
from .learning_topic_registry import (
    learning_topic_registry,
)
from .spoken_audio import (
    SpokenAudioError,
    spoken_audio,
)


BASE_DIR = Path(__file__).resolve().parents[2]


class SpokenExerciseStorage:
    def __init__(
        self,
        base_dir=None,
        preparation=None,
    ):
        self.base_dir = Path(
            base_dir
            if base_dir is not None
            else BASE_DIR / "data" / "spoken_attempts"
        )

        self.preparation = (
            preparation
            if preparation is not None
            else spoken_audio
        )

        self.base_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

    def get_attempt_path(
        self,
        attempt_id,
    ):
        if not isinstance(attempt_id, str):
            raise ValueError(
                "Invalid spoken attempt ID"
            )

        try:
            valid_id = str(UUID(attempt_id))

        except ValueError as error:
            raise ValueError(
                "Invalid spoken attempt ID"
            ) from error

        if valid_id != attempt_id:
            raise ValueError(
                "Invalid spoken attempt ID"
            )

        return self.base_dir / attempt_id

    def create_attempt(
        self,
        task,
        audio_path,
    ):
        task = SpokenExerciseTask.model_validate(
            task
        )

        if task.topic_id is not None:
            learning_topic_registry.require_topic(
                task.topic_id
            )

        audio_path = Path(audio_path)

        size_limit = (
            self.preparation.get_size_limit(
                task.exercise_type.value
            )
        )

        try:
            with audio_path.open("rb") as file:
                audio_data = file.read(
                    size_limit + 1
                )

        except FileNotFoundError as error:
            raise SpokenAudioError(
                "Audio file not found"
            ) from error

        if len(audio_data) > size_limit:
            raise SpokenAudioError(
                "Audio file is too large"
            )

        attempt_id = str(uuid4())

        directory = self.get_attempt_path(
            attempt_id
        )

        temporary_directory = Path(
            mkdtemp(
                prefix=".pending-",
                dir=self.base_dir,
            )
        )

        try:
            recording_path = (
                temporary_directory
                / "user_audio.wav"
            )

            recording_path.write_bytes(
                audio_data
            )

            prepared_audio = (
                self.preparation.prepare(
                    recording_path,
                    task.exercise_type.value,
                )
            )

            attempt = SpokenExerciseAttempt(
                attempt_id=attempt_id,
                created_at=datetime.now(
                    timezone.utc
                ).isoformat(),
                task=task,
                recording=SpokenRecording(
                    duration_seconds=(
                        prepared_audio.duration_seconds
                    ),
                    detected_speech_seconds=(
                        prepared_audio.detected_speech_seconds
                    ),
                    file_size_bytes=(
                        prepared_audio.audio_info.file_size_bytes
                    ),
                    segment_count=(
                        prepared_audio.segment_count
                    ),
                ),
            )

            metadata_path = (
                temporary_directory
                / "attempt.json"
            )

            metadata_path.write_text(
                attempt.model_dump_json(
                    indent=2
                ),
                encoding="utf-8",
            )

            temporary_directory.rename(
                directory
            )

            return attempt

        finally:
            if temporary_directory.exists():
                shutil.rmtree(
                    temporary_directory
                )

    def get_attempt(
        self,
        attempt_id,
    ):
        path = (
            self.get_attempt_path(attempt_id)
            / "attempt.json"
        )

        if not path.is_file():
            raise ValueError(
                "Spoken attempt not found"
            )

        attempt = (
            SpokenExerciseAttempt.model_validate_json(
                path.read_text(
                    encoding="utf-8"
                )
            )
        )

        if attempt.attempt_id != attempt_id:
            raise ValueError(
                "Stored spoken attempt mismatch"
            )

        return attempt

    def get_audio_path(
        self,
        attempt_id,
    ):
        path = (
            self.get_attempt_path(attempt_id)
            / "user_audio.wav"
        )

        if not path.is_file():
            raise ValueError(
                "Spoken recording not found"
            )

        return path

    def list_attempts(
        self,
        exercise_type=None,
    ):
        attempts = []

        for path in self.base_dir.iterdir():
            if (
                not path.is_dir()
                or path.name.startswith(".pending-")
                or not (path / "attempt.json").is_file()
            ):
                continue

            attempt = self.get_attempt(
                path.name
            )

            if (
                exercise_type is not None
                and attempt.task.exercise_type
                != exercise_type
            ):
                continue

            attempts.append(attempt)

        return sorted(
            attempts,
            key=lambda attempt: (
                attempt.created_at,
                attempt.attempt_id,
            ),
            reverse=True,
        )


spoken_exercise_storage = SpokenExerciseStorage()