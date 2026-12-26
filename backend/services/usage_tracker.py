import json
import time

from collections import deque
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


BASE_DIR = Path(__file__).resolve().parents[2]


class UsageTracker:
    def __init__(self, path=None):
        self.path = Path(
            path or BASE_DIR / "data" / "api_usage.json"
        )

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.data = self.load()
        self.audio_events = deque()
        self.request_events = deque(
            self.data.get("request_events", [])
        )

        self.session_start = None
        self.session_audio_seconds = 0
        self.latest_usage = {}

    def load(self):
        if self.path.exists():
            return json.loads(
                self.path.read_text(encoding="utf-8")
            )

        return {
            "days": {},
            "request_events": [],
        }

    def save(self):
        self.data["request_events"] = list(
            self.request_events
        )

        temporary_path = self.path.with_suffix(".tmp")

        temporary_path.write_text(
            json.dumps(self.data, indent=2),
            encoding="utf-8",
        )

        temporary_path.replace(self.path)

    def get_day(self):
        return datetime.now(
            ZoneInfo("America/Los_Angeles")
        ).date().isoformat()

    def get_daily_usage(self):
        day = self.get_day()

        return self.data["days"].setdefault(
            day,
            {
                "requests": 0,
                "sessions": 0,
                "conversation_seconds": 0,
            },
        )

    def register_request(self):
        now = time.time()

        self.request_events.append(now)
        self.get_daily_usage()["requests"] += 1

        self.remove_expired_events()
        self.save()

    def start_session(self):
        self.session_start = time.time()
        self.session_audio_seconds = 0
        self.latest_usage = {}
        self.audio_events.clear()

        self.get_daily_usage()["sessions"] += 1
        self.save()

    def register_audio(self, byte_count):
        audio_seconds = byte_count / 32000

        self.session_audio_seconds += audio_seconds

        self.audio_events.append(
            (time.time(), audio_seconds * 25)
        )

        self.remove_expired_events()

    def register_usage(self, metadata):
        self.latest_usage = metadata.model_dump(
            mode="json",
            exclude_none=True,
        )

    def remove_expired_events(self):
        cutoff = time.time() - 60

        while (
            self.audio_events
            and self.audio_events[0][0] <= cutoff
        ):
            self.audio_events.popleft()

        while (
            self.request_events
            and self.request_events[0] <= cutoff
        ):
            self.request_events.popleft()

    def get_session_seconds(self):
        if self.session_start is None:
            return 0

        return int(time.time() - self.session_start)

    def finish_session(self):
        if self.session_start is None:
            return

        self.get_daily_usage()[
            "conversation_seconds"
        ] += self.get_session_seconds()

        self.session_start = None
        self.save()

    def snapshot(self):
        self.remove_expired_events()

        daily = self.get_daily_usage()
        session_seconds = self.get_session_seconds()

        return {
            "requests_last_minute": len(
                self.request_events
            ),
            "requests_today": daily["requests"],
            "sessions_today": daily["sessions"],
            "estimated_audio_tpm": round(
                sum(
                    tokens
                    for _, tokens in self.audio_events
                )
            ),
            "session_seconds": session_seconds,
            "daily_conversation_seconds": (
                daily["conversation_seconds"]
                + session_seconds
            ),
            "session_audio_seconds": round(
                self.session_audio_seconds,
                2,
            ),
            "latest_usage": self.latest_usage,
        }


usage_tracker = UsageTracker()