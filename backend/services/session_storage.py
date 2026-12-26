import json

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


BASE_DIR = Path(__file__).resolve().parents[2]


class SessionStorage:
    def __init__(self, base_dir=None):
        self.base_dir = Path(
            base_dir or BASE_DIR / "data" / "sessions"
        )

        self.base_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

    @staticmethod
    def utc_now():
        return datetime.now(timezone.utc).isoformat()

    def get_session_path(self, session_id):
        return self.base_dir / session_id

    def write_json(self, path, data):
        temporary_path = path.with_suffix(".tmp")

        temporary_path.write_text(
            json.dumps(
                data,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        temporary_path.replace(path)

    def create_session(self, mode="free_conversation", model=None):
        session_id = str(uuid4())

        session_path = self.get_session_path(session_id)
        session_path.mkdir()

        metadata = {
            "session_id": session_id,
            "mode": mode,
            "model": model,
            "language": "it",
            "status": "in_progress",
            "started_at": self.utc_now(),
            "ended_at": None,
            "duration_seconds": None,
            "end_reason": None,
            "analysis_status": "pending",
            "usage": {},
        }

        self.write_json(
            session_path / "metadata.json",
            metadata,
        )

        self.write_json(
            session_path / "transcript.json",
            [],
        )

        (session_path / "events.jsonl").touch()

        return session_id

    def get_metadata(self, session_id):
        path = (
            self.get_session_path(session_id)
            / "metadata.json"
        )

        return json.loads(
            path.read_text(encoding="utf-8")
        )

    def update_metadata(self, session_id, updates):
        metadata = self.get_metadata(session_id)
        metadata.update(updates)

        self.write_json(
            self.get_session_path(session_id)
            / "metadata.json",
            metadata,
        )

        return metadata

    def append_event(self, session_id, event):
        path = (
            self.get_session_path(session_id)
            / "events.jsonl"
        )

        with path.open("a", encoding="utf-8") as file:
            file.write(
                json.dumps(
                    event,
                    ensure_ascii=False,
                ) + "\n"
            )

    def save_transcript(self, session_id, messages):
        self.write_json(
            self.get_session_path(session_id)
            / "transcript.json",
            messages,
        )

    def get_transcript(self, session_id):
        path = (
            self.get_session_path(session_id)
            / "transcript.json"
        )

        return json.loads(
            path.read_text(encoding="utf-8")
        )

    def finish_session(
        self,
        session_id,
        duration_seconds,
        status="completed",
        end_reason="user_stopped",
        usage=None,
    ):
        return self.update_metadata(
            session_id,
            {
                "status": status,
                "ended_at": self.utc_now(),
                "duration_seconds": round(
                    duration_seconds,
                    3,
                ),
                "end_reason": end_reason,
                "usage": usage or {},
            },
        )

    def list_sessions(self):
        sessions = []

        for path in self.base_dir.glob("*/metadata.json"):
            metadata = json.loads(
                path.read_text(encoding="utf-8")
            )

            sessions.append(metadata)

        return sorted(
            sessions,
            key=lambda session: session["started_at"],
            reverse=True,
        )


session_storage = SessionStorage()