import time
import wave

from pathlib import Path


class SessionRecorder:
    USER_SAMPLE_RATE = 16000
    TUTOR_SAMPLE_RATE = 24000

    CHANNELS = 1
    SAMPLE_WIDTH = 2

    def __init__(self, session_path):
        self.session_path = Path(session_path)

        self.user_file = None
        self.tutor_file = None

        self.started_at = None

        self.user_bytes = 0
        self.tutor_bytes = 0

    def open_audio_file(self, filename, sample_rate):
        path = self.session_path / filename

        audio_file = wave.open(
            str(path),
            "wb",
        )

        audio_file.setnchannels(self.CHANNELS)
        audio_file.setsampwidth(self.SAMPLE_WIDTH)
        audio_file.setframerate(sample_rate)

        return audio_file

    def start(self):
        if self.started_at is not None:
            raise RuntimeError("Recorder already started")

        self.user_file = self.open_audio_file(
            "user_audio.wav",
            self.USER_SAMPLE_RATE,
        )

        try:
            self.tutor_file = self.open_audio_file(
                "tutor_audio.wav",
                self.TUTOR_SAMPLE_RATE,
            )

        except Exception:
            self.user_file.close()
            self.user_file = None
            raise

        self.started_at = time.monotonic()

    def elapsed_seconds(self):
        if self.started_at is None:
            return 0.0

        return time.monotonic() - self.started_at

    def write_user_audio(self, data):
        if self.user_file is None:
            raise RuntimeError("Recorder is not active")

        if len(data) % self.SAMPLE_WIDTH:
            raise ValueError("Invalid PCM audio length")

        self.user_file.writeframes(data)
        self.user_bytes += len(data)

    def write_tutor_audio(self, data):
        if self.tutor_file is None:
            raise RuntimeError("Recorder is not active")

        if len(data) % self.SAMPLE_WIDTH:
            raise ValueError("Invalid PCM audio length")

        self.tutor_file.writeframes(data)
        self.tutor_bytes += len(data)

    def get_user_audio_seconds(self):
        return self.user_bytes / (
            self.USER_SAMPLE_RATE
            * self.CHANNELS
            * self.SAMPLE_WIDTH
        )

    def get_tutor_audio_seconds(self):
        return self.tutor_bytes / (
            self.TUTOR_SAMPLE_RATE
            * self.CHANNELS
            * self.SAMPLE_WIDTH
        )

    def get_stats(self):
        return {
            "user_audio_seconds": round(
                self.get_user_audio_seconds(),
                3,
            ),
            "tutor_audio_seconds": round(
                self.get_tutor_audio_seconds(),
                3,
            ),
            "user_audio_bytes": self.user_bytes,
            "tutor_audio_bytes": self.tutor_bytes,
            "user_sample_rate": self.USER_SAMPLE_RATE,
            "tutor_sample_rate": self.TUTOR_SAMPLE_RATE,
        }

    def stop(self):
        try:
            if self.user_file is not None:
                self.user_file.close()

        finally:
            self.user_file = None

            try:
                if self.tutor_file is not None:
                    self.tutor_file.close()

            finally:
                self.tutor_file = None

        return self.get_stats()