from datetime import datetime, timezone

from ..models.target_tracking import (
    SessionTargetReport,
    TargetHistory,
    TargetResult,
    TargetStatus,
)
from .analysis_storage import analysis_storage
from .session_storage import session_storage


class TargetTrackingService:
    def __init__(
        self,
        storage=None,
        analyses=None,
    ):
        self.storage = (
            storage
            if storage is not None
            else session_storage
        )

        self.analyses = (
            analyses
            if analyses is not None
            else analysis_storage
        )

    def classify(self, statistics):
        if (
            statistics is None
            or statistics.total_observations == 0
        ):
            return TargetStatus.NOT_OBSERVED

        if statistics.confirmed_uses == 0:
            return TargetStatus.UNCONFIRMED

        if statistics.incorrect_uses == 0:
            return TargetStatus.CORRECT_ONLY

        if statistics.correct_uses == 0:
            return TargetStatus.INCORRECT_ONLY

        return TargetStatus.MIXED

    def get_targets(self, metadata):
        guidance_metadata = (
            metadata.get("conversation_guidance") or {}
        )

        guidance = (
            guidance_metadata.get("guidance") or {}
        )

        names = {
            item["topic_id"]: item["topic_name"]
            for item in guidance.get("targets", [])
        }

        return [
            {
                "topic_id": topic_id,
                "topic_name": names.get(
                    topic_id,
                    topic_id,
                ),
            }
            for topic_id in dict.fromkeys(
                guidance_metadata.get(
                    "target_topic_ids",
                    [],
                )
            )
        ]

    def build_target(
        self,
        target,
        statistics=None,
        analyzed=False,
    ):
        if not analyzed:
            return TargetResult(
                topic_id=target["topic_id"],
                topic_name=target["topic_name"],
                status=TargetStatus.NOT_ANALYZED,
            )

        status = self.classify(statistics)

        if statistics is None:
            return TargetResult(
                topic_id=target["topic_id"],
                topic_name=target["topic_name"],
                status=status,
            )

        return TargetResult(
            topic_id=target["topic_id"],
            topic_name=target["topic_name"],
            status=status,
            correct_uses=statistics.correct_uses,
            incorrect_uses=statistics.incorrect_uses,
            uncertain_uses=statistics.uncertain_uses,
            suggestions=statistics.suggestions,
            unverified_uses=statistics.unverified_uses,
            self_corrections=statistics.self_corrections,
            assisted_corrections=(
                statistics.assisted_corrections
            ),
        )

    def build_session_report(self, metadata):
        session_id = metadata["session_id"]

        targets = self.get_targets(metadata)

        version = metadata.get("analysis_version")

        warnings = []

        analyzed = False

        statistics = {}

        if targets and version is not None:
            try:
                record = self.analyses.get_analysis(
                    session_id,
                    version=version,
                )

            except (OSError, ValueError):
                record = None

                warnings.append(
                    f"Analysis unavailable: {session_id}"
                )

            if record is None:
                warnings.append(
                    f"Analysis record missing: {session_id}"
                )

            elif record.session_id != session_id:
                warnings.append(
                    f"Analysis session mismatch: {session_id}"
                )

            elif (
                record.learning_data is None
                or record.learning_data.version != "1.1"
            ):
                warnings.append(
                    f"Compatible learning data unavailable: "
                    f"{session_id}"
                )

            else:
                analyzed = True

                statistics = {
                    item.topic_id: item
                    for item in (
                        record.learning_data.topic_statistics
                    )
                }

        return SessionTargetReport(
            session_id=session_id,
            started_at=metadata["started_at"],
            analysis_status=metadata.get(
                "analysis_status",
                "pending",
            ),
            analysis_version=version,
            learning_data_available=analyzed,
            targets=[
                self.build_target(
                    target,
                    statistics.get(target["topic_id"]),
                    analyzed=analyzed,
                )
                for target in targets
            ],
            warnings=list(dict.fromkeys(warnings)),
        )

    def get_session_report(self, session_id):
        metadata = self.storage.get_metadata(
            session_id
        )

        return self.build_session_report(metadata)

    def build_history(self):
        reports = []

        warnings = []

        sessions = sorted(
            self.storage.list_sessions(),
            key=lambda item: (
                item["started_at"],
                item["session_id"],
            ),
        )

        for metadata in sessions:
            if metadata["status"] == "in_progress":
                continue

            if not self.get_targets(metadata):
                continue

            report = self.build_session_report(
                metadata
            )

            reports.append(report)

            warnings.extend(report.warnings)

        return TargetHistory(
            generated_at=datetime.now(
                timezone.utc
            ).isoformat(),
            sessions=reports,
            warnings=list(dict.fromkeys(warnings)),
        )

    def get_summary(self, history=None):
        if history is None:
            history = self.build_history()

        targets = [
            target
            for session in history.sessions
            for target in session.targets
        ]

        by_status = {
            status.value: 0
            for status in TargetStatus
        }

        for target in targets:
            by_status[target.status.value] += 1

        return {
            "sessions_with_targets": len(
                history.sessions
            ),
            "evaluated_sessions": sum(
                session.learning_data_available
                for session in history.sessions
            ),
            "target_count": len(targets),
            "observed_targets": sum(
                target.total_observations > 0
                for target in targets
            ),
            "confirmed_targets": sum(
                target.confirmed_uses > 0
                for target in targets
            ),
            "by_status": by_status,
            "sessions": [
                {
                    "session_id": session.session_id,
                    "analysis_version": (
                        session.analysis_version
                    ),
                    "analysis_status": (
                        session.analysis_status
                    ),
                    "observation_coverage": (
                        session.observation_coverage
                    ),
                    "targets": [
                        {
                            **target.model_dump(mode="json"),
                            "accuracy": target.accuracy,
                        }
                        for target in session.targets
                    ],
                }
                for session in history.sessions
            ],
            "warnings": history.warnings,
        }


target_tracking = TargetTrackingService()