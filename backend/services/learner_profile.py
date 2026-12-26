from collections import defaultdict
from datetime import datetime, timezone

from ..models.learner_profile import (
    LearnerProfile,
    ProfileSession,
    TopicProgress,
)

from ..models.learning_attempt import (
    LearningTopicStatistics,
)

from .session_storage import session_storage
from .analysis_storage import AnalysisStorage

from .learning_topic_registry import (
    learning_topic_registry,
)


class LearnerProfileService:
    RECENT_WINDOW_SESSIONS = 5

    SUPPORTED_LEARNING_DATA_VERSIONS = {
        "1.1",
    }

    STATISTIC_FIELDS = (
        "correct_uses",
        "incorrect_uses",
        "uncertain_uses",
        "suggestions",
        "unverified_uses",
        "self_corrections",
        "assisted_corrections",
    )

    def __init__(
        self,
        storage=None,
        analyses=None,
        registry=None,
    ):
        self.storage = (
            storage
            if storage is not None
            else session_storage
        )

        self.analyses = (
            analyses
            if analyses is not None
            else AnalysisStorage(
                storage=self.storage,
            )
        )

        self.registry = (
            registry
            if registry is not None
            else learning_topic_registry
        )

    @staticmethod
    def utc_now():
        return datetime.now(
            timezone.utc
        ).isoformat()

    def aggregate_statistics(
        self,
        topic_id,
        topic_name,
        observations,
    ):
        statistics = LearningTopicStatistics(
            topic_id=topic_id,
            topic_name=topic_name,
        )

        for observation in observations:
            for field in self.STATISTIC_FIELDS:
                setattr(
                    statistics,
                    field,
                    getattr(statistics, field)
                    + getattr(observation, field),
                )

        return statistics

    @staticmethod
    def assessment_counts(assessment):
        return (
            assessment.opportunities,
            assessment.correct_uses,
            assessment.incorrect_uses,
            assessment.uncertain_uses,
        )

    def assessment_matches(
        self,
        statistics,
        assessments,
    ):
        matching = [
            assessment
            for assessment in assessments
            if assessment.topic_id
            == statistics.topic_id
        ]

        if not matching:
            return statistics.opportunities == 0

        if len(matching) != 1:
            return False

        return (
            self.assessment_counts(
                statistics
            )
            == self.assessment_counts(
                matching[0]
            )
        )

    def build_topic_progress(
        self,
        topic,
        observations,
    ):
        recent_observations = observations[
            -self.RECENT_WINDOW_SESSIONS:
        ]

        lifetime = self.aggregate_statistics(
            topic_id=topic.topic_id,
            topic_name=topic.name_it,
            observations=[
                item["statistics"]
                for item in observations
            ],
        )

        recent = self.aggregate_statistics(
            topic_id=topic.topic_id,
            topic_name=topic.name_it,
            observations=[
                item["statistics"]
                for item in recent_observations
            ],
        )

        error_observations = [
            item
            for item in observations
            if item["statistics"].incorrect_uses > 0
        ]

        return TopicProgress(
            topic_id=topic.topic_id,
            topic_name=topic.name_it,
            lifetime=lifetime,
            recent=recent,
            observed_sessions=len(
                observations
            ),
            confirmed_sessions=sum(
                item["statistics"].confirmed_uses > 0
                for item in observations
            ),
            error_sessions=len(
                error_observations
            ),
            recent_observed_sessions=len(
                recent_observations
            ),
            assessment_mismatch_sessions=sum(
                not item["assessment_matches"]
                for item in observations
            ),
            first_observed_at=(
                observations[0]["started_at"]
                if observations
                else None
            ),
            last_observed_at=(
                observations[-1]["started_at"]
                if observations
                else None
            ),
            last_error_at=(
                error_observations[-1]["started_at"]
                if error_observations
                else None
            ),
        )

    def build_profile(self):
        profile_sessions = []
        skipped_session_ids = []
        warnings = []

        topic_observations = defaultdict(list)

        sessions = sorted(
            self.storage.list_sessions(),
            key=lambda session: (
                session["started_at"],
                session["session_id"],
            ),
        )

        for metadata in sessions:
            session_id = metadata["session_id"]

            if metadata["status"] == "in_progress":
                continue

            version = metadata.get(
                "analysis_version"
            )

            if not isinstance(version, int) or version < 1:
                continue

            try:
                record = self.analyses.get_analysis(
                    session_id,
                    version=version,
                )

            except (OSError, ValueError):
                skipped_session_ids.append(
                    session_id
                )

                warnings.append(
                    f"Analysis unavailable: {session_id}"
                )

                continue

            if (
                record is None
                or record.session_id != session_id
            ):
                skipped_session_ids.append(
                    session_id
                )

                warnings.append(
                    f"Invalid analysis record: {session_id}"
                )

                continue

            learning_data = record.learning_data

            if learning_data is None:
                skipped_session_ids.append(
                    session_id
                )

                warnings.append(
                    f"Learning data unavailable: "
                    f"{session_id}"
                )

                continue

            if (
                learning_data.version
                not in self.SUPPORTED_LEARNING_DATA_VERSIONS
            ):
                skipped_session_ids.append(
                    session_id
                )

                warnings.append(
                    f"Unsupported learning data version: "
                    f"{session_id}"
                )

                continue

            started_at = metadata["started_at"]

            profile_sessions.append(
                ProfileSession(
                    session_id=session_id,
                    analysis_version=version,
                    started_at=started_at,
                    duration_seconds=(
                        metadata.get(
                            "duration_seconds"
                        ) or 0
                    ),
                    analysis_schema_version=(
                        record.schema_version
                    ),
                    learning_data_version=(
                        learning_data.version
                    ),
                    audio_analyzed=(
                        record.audio_analyzed
                    ),
                )
            )

            for statistics in (
                learning_data.topic_statistics
            ):
                if not self.registry.exists(
                    statistics.topic_id
                ):
                    warnings.append(
                        f"Unknown profile topic: "
                        f"{statistics.topic_id}"
                    )

                    continue

                if statistics.total_observations == 0:
                    continue

                topic_observations[
                    statistics.topic_id
                ].append(
                    {
                        "started_at": started_at,
                        "statistics": statistics,
                        "assessment_matches": (
                            self.assessment_matches(
                                statistics,
                                record.result.topic_assessments,
                            )
                        ),
                    }
                )

        topics = [
            self.build_topic_progress(
                topic,
                topic_observations.get(
                    topic.topic_id,
                    [],
                ),
            )
            for topic in self.registry.list_topics()
        ]

        return LearnerProfile(
            generated_at=self.utc_now(),
            topic_catalog_version=(
                self.registry.version
            ),
            recent_window_sessions=(
                self.RECENT_WINDOW_SESSIONS
            ),
            conversation_seconds=round(
                sum(
                    session.duration_seconds
                    for session in profile_sessions
                ),
                3,
            ),
            sessions=profile_sessions,
            topics=topics,
            skipped_session_ids=(
                skipped_session_ids
            ),
            warnings=list(dict.fromkeys(warnings)),
        )


learner_profile = LearnerProfileService()