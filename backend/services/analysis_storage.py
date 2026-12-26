import json

from ..models.analysis import AnalysisRecord
from .session_storage import session_storage


class AnalysisStorage:
    def __init__(self, storage=None):
        self.storage = storage or session_storage

    def get_analysis_path(self, session_id):
        return (
            self.storage.get_session_path(session_id)
            / "analyses"
        )

    def get_version_path(self, session_id, version):
        return (
            self.get_analysis_path(session_id)
            / f"version_{version:04d}.json"
        )

    def list_versions(self, session_id):
        analysis_path = self.get_analysis_path(
            session_id
        )

        versions = [
            int(path.stem.removeprefix("version_"))
            for path in analysis_path.glob("version_*.json")
            if path.stem.removeprefix("version_").isdigit()
        ]

        return sorted(versions)

    def start_analysis(self, session_id):
        metadata = self.storage.get_metadata(
            session_id
        )

        if metadata["status"] == "in_progress":
            raise ValueError(
                "Cannot analyze an active conversation"
            )

        if metadata["analysis_status"] == "processing":
            raise ValueError(
                "Analysis is already in progress"
            )

        return self.storage.update_metadata(
            session_id,
            {
                "analysis_status": "processing",
                "analysis_started_at": self.storage.utc_now(),
                "analysis_attempts": (
                    metadata.get("analysis_attempts", 0) + 1
                ),
                "analysis_error": None,
            },
        )

    def save_analysis(self, record: AnalysisRecord):
        session_id = record.session_id

        metadata = self.storage.get_metadata(
            session_id
        )

        if metadata["analysis_status"] != "processing":
            raise ValueError(
                "Analysis has not been started"
            )

        analysis_path = self.get_analysis_path(
            session_id
        )

        analysis_path.mkdir(
            parents=True,
            exist_ok=True,
        )

        versions = self.list_versions(session_id)

        version = max(versions, default=0) + 1

        output_path = self.get_version_path(
            session_id,
            version,
        )

        self.storage.write_json(
            output_path,
            record.model_dump(mode="json"),
        )

        self.storage.update_metadata(
            session_id,
            {
                "analysis_status": "completed",
                "analysis_version": version,
                "analysis_completed_at": (
                    self.storage.utc_now()
                ),
                "analysis_model": record.model,
                "analysis_prompt_version": (
                    record.prompt_version
                ),
                "analysis_schema_version": (
                    record.schema_version
                ),
                "analysis_audio_analyzed": (
                    record.audio_analyzed
                ),
                "analysis_usage": record.usage,
                "analysis_error": None,
            },
        )

        return version

    def fail_analysis(
        self,
        session_id,
        error_type,
        message,
        retryable=False,
    ):
        metadata = self.storage.get_metadata(
            session_id
        )

        if metadata["analysis_status"] != "processing":
            raise ValueError(
                "Analysis has not been started"
            )

        return self.storage.update_metadata(
            session_id,
            {
                "analysis_status": "failed",
                "analysis_failed_at": (
                    self.storage.utc_now()
                ),
                "analysis_error": {
                    "type": error_type,
                    "message": message,
                    "retryable": retryable,
                },
            },
        )

    def get_analysis(
        self,
        session_id,
        version=None,
    ):
        metadata = self.storage.get_metadata(
            session_id
        )

        if version is None:
            version = metadata.get("analysis_version")

        if version is None:
            return None

        path = self.get_version_path(
            session_id,
            version,
        )

        data = json.loads(
            path.read_text(encoding="utf-8")
        )

        return AnalysisRecord.model_validate(data)

    def get_analysis_history(self, session_id):
        self.storage.get_metadata(session_id)

        history = []

        for version in self.list_versions(session_id):
            record = self.get_analysis(
                session_id,
                version,
            )

            history.append(
                {
                    "version": version,
                    "model": record.model,
                    "created_at": record.created_at,
                    "schema_version": record.schema_version,
                    "prompt_version": record.prompt_version,
                    "audio_analyzed": record.audio_analyzed,
                    "usage": record.usage,
                }
            )

        return history


analysis_storage = AnalysisStorage()