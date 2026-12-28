from dataclasses import dataclass
from pathlib import Path

from .audio_preparation import (
    AudioInfo,
    AudioPreparationError,
    audio_preparation,
)
from .speech_activity import (
    SpeechSegment,
    speech_activity,
)


class SpokenAudioError(ValueError):
    pass


@dataclass(frozen=True)
class SpokenAudioInfo:
    exercise_type: str

    audio_info: AudioInfo

    detected_speech_seconds: float

    segments: tuple[SpeechSegment, ...]

    @property
    def duration_seconds(self):
        return self.audio_info.duration_seconds

    @property
    def speech_ratio(self):
        return (
            self.detected_speech_seconds
            / self.duration_seconds
        )

    @property
    def segment_count(self):
        return len(self.segments)

    def to_dict(self):
        return {
            "exercise_type": self.exercise_type,
            **self.audio_info.to_dict(),
            "detected_speech_seconds": round(
                self.detected_speech_seconds,
                3,
            ),
            "speech_ratio": round(
                self.speech_ratio,
                4,
            ),
            "segment_count": self.segment_count,
            "segments": [
                segment.to_dict()
                for segment in self.segments
            ],
        }


class SpokenAudioPreparation:
    DURATION_LIMITS = {
        "pronunciation": 15,
        "shadowing": 30,
        "oral_response": 60,
    }

    MIN_DURATION_SECONDS = 0.1

    MIN_SPEECH_SECONDS = 0.1

    BYTES_PER_SECOND = 32000

    HEADER_ALLOWANCE_BYTES = 65536

    def __init__(
        self,
        preparation=None,
        activity=None,
    ):
        self.preparation = (
            preparation
            if preparation is not None
            else audio_preparation
        )

        self.activity = (
            activity
            if activity is not None
            else speech_activity
        )

    def get_duration_limit(
        self,
        exercise_type,
    ):
        if exercise_type not in self.DURATION_LIMITS:
            raise SpokenAudioError(
                "Unsupported spoken exercise type"
            )

        return self.DURATION_LIMITS[
            exercise_type
        ]

    def get_size_limit(
        self,
        exercise_type,
    ):
        duration_limit = (
            self.get_duration_limit(
                exercise_type
            )
        )

        return (
            duration_limit
            * self.BYTES_PER_SECOND
            + self.HEADER_ALLOWANCE_BYTES
        )

    def prepare(
        self,
        path,
        exercise_type,
    ):
        duration_limit = (
            self.get_duration_limit(
                exercise_type
            )
        )

        path = Path(path)

        if not path.is_file():
            raise SpokenAudioError(
                "Audio file not found"
            )

        try:
            file_size = path.stat().st_size

            if file_size > self.get_size_limit(
                exercise_type
            ):
                raise SpokenAudioError(
                    "Audio file is too large"
                )

            audio_info = (
                self.preparation.inspect_audio(path)
            )

        except AudioPreparationError as error:
            raise SpokenAudioError(
                str(error)
            ) from error

        except OSError as error:
            raise SpokenAudioError(
                "Could not read audio file"
            ) from error

        if (
            audio_info.duration_seconds
            < self.MIN_DURATION_SECONDS
        ):
            raise SpokenAudioError(
                "Audio recording is too short"
            )

        if (
            audio_info.duration_seconds
            > duration_limit
        ):
            raise SpokenAudioError(
                f"Audio recording exceeds "
                f"{duration_limit} seconds"
            )

        raw_segments = (
            self.activity.detect_segments(
                audio_info
            )
        )

        detected_speech_seconds = sum(
            segment.duration_seconds
            for segment in raw_segments
        )

        if (
            detected_speech_seconds + 1e-9
            < self.MIN_SPEECH_SECONDS
        ):
            raise SpokenAudioError(
                "Insufficient speech detected"
            )

        segments = (
            self.activity.merge_segments(
                raw_segments
            )
        )

        return SpokenAudioInfo(
            exercise_type=exercise_type,
            audio_info=audio_info,
            detected_speech_seconds=(
                detected_speech_seconds
            ),
            segments=tuple(segments),
        )


spoken_audio = SpokenAudioPreparation()