import wave

from dataclasses import dataclass
from pathlib import Path

from .session_storage import session_storage


class AudioPreparationError(ValueError):
    pass


@dataclass(frozen=True)
class AudioInfo:
    path: Path
    mime_type: str
    sample_rate: int
    channels: int
    sample_width: int
    frame_count: int
    duration_seconds: float
    file_size_bytes: int

    @property
    def file_size_mb(self):
        return self.file_size_bytes / 1_000_000

    def to_dict(self):
        return {
            "mime_type": self.mime_type,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "sample_width": self.sample_width,
            "frame_count": self.frame_count,
            "duration_seconds": round(
                self.duration_seconds, 3
            ),
            "file_size_bytes": self.file_size_bytes,
        }


class AudioPreparation:
    def __init__(self, storage=None):
        self.storage = storage or session_storage

    def get_audio_path(self, session_id):
        return (
            self.storage.get_session_path(session_id)
            / "user_audio.wav"
        )

    def inspect_audio(self, path):
        path = Path(path)

        if not path.is_file():
            raise AudioPreparationError(
                "Audio file not found"
            )

        try:
            with wave.open(str(path), "rb") as audio:
                sample_rate = audio.getframerate()
                channels = audio.getnchannels()
                sample_width = audio.getsampwidth()
                frame_count = audio.getnframes()
                compression = audio.getcomptype()

                if frame_count == 0:
                    raise AudioPreparationError(
                        "Audio file is empty"
                    )

                if compression != "NONE":
                    raise AudioPreparationError(
                        "Unsupported audio compression"
                    )

                if sample_rate != 16000:
                    raise AudioPreparationError(
                        "Expected 16000 Hz audio"
                    )

                if channels != 1:
                    raise AudioPreparationError(
                        "Expected mono audio"
                    )

                if sample_width != 2:
                    raise AudioPreparationError(
                        "Expected 16-bit PCM audio"
                    )

                expected_bytes = (
                    frame_count
                    * channels
                    * sample_width
                )

                actual_bytes = 0

                while actual_bytes < expected_bytes:
                    chunk = audio.readframes(16000)

                    if not chunk:
                        break

                    actual_bytes += len(chunk)

                if actual_bytes != expected_bytes:
                    raise AudioPreparationError(
                        "Incomplete audio data"
                    )

        except (wave.Error, EOFError) as error:
            raise AudioPreparationError(
                "Invalid WAV file"
            ) from error

        return AudioInfo(
            path=path,
            mime_type="audio/wav",
            sample_rate=sample_rate,
            channels=channels,
            sample_width=sample_width,
            frame_count=frame_count,
            duration_seconds=(
                frame_count / sample_rate
            ),
            file_size_bytes=path.stat().st_size,
        )

    def prepare(self, session_id):
        metadata = self.storage.get_metadata(
            session_id
        )

        if metadata["status"] == "in_progress":
            raise AudioPreparationError(
                "Cannot prepare audio for an active session"
            )

        path = self.get_audio_path(session_id)

        return self.inspect_audio(path)

    def is_available(self, session_id):
        try:
            self.prepare(session_id)

        except AudioPreparationError:
            return False

        return True


audio_preparation = AudioPreparation()