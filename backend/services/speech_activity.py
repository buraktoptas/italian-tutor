import re
import wave

from dataclasses import dataclass

import webrtcvad

from .audio_preparation import audio_preparation
from .session_storage import session_storage


@dataclass(frozen=True)
class SpeechSegment:
    start_seconds: float
    end_seconds: float

    @property
    def duration_seconds(self):
        return self.end_seconds - self.start_seconds

    def to_dict(self):
        return {
            "start_seconds": round(
                self.start_seconds, 3
            ),
            "end_seconds": round(
                self.end_seconds, 3
            ),
            "duration_seconds": round(
                self.duration_seconds, 3
            ),
        }


class SpeechActivity:
    FRAME_DURATION_MS = 20
    SAMPLE_RATE = 16000
    SAMPLE_WIDTH = 2

    def __init__(
        self,
        preparation=None,
        storage=None,
        vad_factory=None,
        aggressiveness=2,
        minimum_speech_seconds=0.1,
        merge_gap_seconds=0.2,
    ):
        self.preparation = (
            preparation or audio_preparation
        )

        self.storage = storage or session_storage

        self.vad_factory = (
            vad_factory or webrtcvad.Vad
        )

        self.aggressiveness = aggressiveness

        self.minimum_speech_seconds = (
            minimum_speech_seconds
        )

        self.merge_gap_seconds = (
            merge_gap_seconds
        )

    def detect_segments(self, audio_info):
        vad = self.vad_factory(
            self.aggressiveness
        )

        samples_per_frame = (
            self.SAMPLE_RATE
            * self.FRAME_DURATION_MS
            // 1000
        )

        frame_bytes = (
            samples_per_frame
            * self.SAMPLE_WIDTH
        )

        frame_seconds = (
            self.FRAME_DURATION_MS / 1000
        )

        segments = []
        speech_start = None
        frame_index = 0

        with wave.open(
            str(audio_info.path), "rb"
        ) as audio:
            while True:
                frame = audio.readframes(
                    samples_per_frame
                )

                if len(frame) != frame_bytes:
                    break

                timestamp = (
                    frame_index * frame_seconds
                )

                is_speech = vad.is_speech(
                    frame,
                    self.SAMPLE_RATE,
                )

                if is_speech:
                    if speech_start is None:
                        speech_start = timestamp

                elif speech_start is not None:
                    segments.append(
                        SpeechSegment(
                            start_seconds=speech_start,
                            end_seconds=timestamp,
                        )
                    )

                    speech_start = None

                frame_index += 1

        if speech_start is not None:
            segments.append(
                SpeechSegment(
                    start_seconds=speech_start,
                    end_seconds=min(
                        frame_index * frame_seconds,
                        audio_info.duration_seconds,
                    ),
                )
            )

        return segments

    def merge_segments(self, segments):
        if not segments:
            return []

        merged = [segments[0]]

        for segment in segments[1:]:
            previous = merged[-1]

            gap = (
                segment.start_seconds
                - previous.end_seconds
            )

            if gap <= self.merge_gap_seconds + 1e-9:
                merged[-1] = SpeechSegment(
                    start_seconds=previous.start_seconds,
                    end_seconds=max(
                        previous.end_seconds,
                        segment.end_seconds,
                    ),
                )

            else:
                merged.append(segment)

        return [
            segment
            for segment in merged
            if (
                segment.duration_seconds + 1e-9
                >= self.minimum_speech_seconds
            )
        ]

    def count_words(self, messages):
        text = " ".join(
            message["text"]
            for message in messages
            if message["speaker"] == "user"
        )

        words = re.findall(
            r"[^\W\d_]+(?:['’][^\W\d_]+)*",
            text,
            flags=re.UNICODE,
        )

        return len(words)

    def analyze(self, session_id):
        audio_info = self.preparation.prepare(
            session_id
        )

        raw_segments = self.detect_segments(
            audio_info
        )

        segments = self.merge_segments(
            raw_segments
        )

        messages = self.storage.get_transcript(
            session_id
        )

        word_count = self.count_words(
            messages
        )

        recording_seconds = (
            audio_info.duration_seconds
        )

        detected_speech_seconds = sum(
            segment.duration_seconds
            for segment in raw_segments
        )

        speech_segment_seconds = sum(
            segment.duration_seconds
            for segment in segments
        )

        non_speech_seconds = max(
            0,
            recording_seconds
            - detected_speech_seconds,
        )

        speech_ratio = (
            detected_speech_seconds
            / recording_seconds
        )

        words_per_minute = (
            word_count
            / (speech_segment_seconds / 60)
            if speech_segment_seconds >= 5
            and word_count > 0
            else None
        )

        return {
            "method": "webrtcvad",
            "aggressiveness": self.aggressiveness,
            "frame_duration_ms": self.FRAME_DURATION_MS,
            "recording_seconds": round(
                recording_seconds, 3
            ),
            "detected_speech_seconds": round(
                detected_speech_seconds, 3
            ),
            "speech_segment_seconds": round(
                speech_segment_seconds, 3
            ),
            "non_speech_seconds": round(
                non_speech_seconds, 3
            ),
            "speech_ratio": round(
                speech_ratio, 4
            ),
            "word_count": word_count,
            "words_per_minute": (
                round(words_per_minute, 2)
                if words_per_minute is not None
                else None
            ),
            "segment_count": len(segments),
            "segments": [
                segment.to_dict()
                for segment in segments
            ],
        }


speech_activity = SpeechActivity()