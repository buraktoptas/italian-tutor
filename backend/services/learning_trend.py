from datetime import datetime, timezone

from ..models.learning_trend import (
    LearningTrendReport,
    SessionTopicObservation,
    TopicTrend,
    TrendDirection,
    TrendPeriod,
)
from .analysis_storage import analysis_storage
from .learner_profile import learner_profile


class LearningTrendService:
    MAX_PERIOD_SESSIONS = 3

    MIN_PERIOD_SESSIONS = 2

    MIN_PERIOD_CONFIRMED_USES = 4

    CHANGE_THRESHOLD = 15

    EXPLANATIONS = {
        TrendDirection.NOT_OBSERVED: (
            "Bu konuda henüz doğrulanmış kullanım bulunmuyor."
        ),
        TrendDirection.INSUFFICIENT_EVIDENCE: (
            "Bu konudaki gelişimini ölçmek için "
            "daha fazla konuşma örneği gerekiyor."
        ),
        TrendDirection.IMPROVING: (
            "Son konuşmalarındaki doğru kullanım oranı "
            "önceki konuşmalarına göre yükseliyor."
        ),
        TrendDirection.STABLE: (
            "Son konuşmalarınla önceki konuşmaların "
            "arasında belirgin bir değişiklik görülmüyor."
        ),
        TrendDirection.DECLINING: (
            "Son konuşmalarındaki doğru kullanım oranı "
            "azaldı. Bu konuyu tekrar etmek yararlı olabilir."
        ),
    }

    def __init__(
        self,
        analyses=None,
        profiles=None,
    ):
        self.analyses = (
            analyses
            if analyses is not None
            else analysis_storage
        )

        self.profiles = (
            profiles
            if profiles is not None
            else learner_profile
        )

    def build_period(self, observations):
        return TrendPeriod(
            session_ids=[
                item.session_id
                for item in observations
            ],
            correct_uses=sum(
                item.correct_uses
                for item in observations
            ),
            incorrect_uses=sum(
                item.incorrect_uses
                for item in observations
            ),
            started_at=(
                observations[0].started_at
                if observations
                else None
            ),
            ended_at=(
                observations[-1].started_at
                if observations
                else None
            ),
        )

    def split_periods(self, observations):
        window = min(
            self.MAX_PERIOD_SESSIONS,
            len(observations) // 2,
        )

        if window == 0:
            return [], observations

        previous = observations[
            -2 * window:-window
        ]

        recent = observations[-window:]

        return previous, recent

    def has_sufficient_evidence(
        self,
        previous,
        recent,
    ):
        return (
            previous.sessions
            >= self.MIN_PERIOD_SESSIONS
            and recent.sessions
            >= self.MIN_PERIOD_SESSIONS
            and previous.confirmed_uses
            >= self.MIN_PERIOD_CONFIRMED_USES
            and recent.confirmed_uses
            >= self.MIN_PERIOD_CONFIRMED_USES
        )

    def classify(self, change):
        if change >= self.CHANGE_THRESHOLD:
            return TrendDirection.IMPROVING

        if change <= -self.CHANGE_THRESHOLD:
            return TrendDirection.DECLINING

        return TrendDirection.STABLE

    def evaluate_topic(
        self,
        topic_id,
        topic_name,
        observations,
        assessment_mismatch=False,
    ):
        observations = sorted(
            (
                item
                for item in observations
                if item.confirmed_uses > 0
            ),
            key=lambda item: (
                item.started_at,
                item.session_id,
            ),
        )

        previous_items, recent_items = (
            self.split_periods(observations)
        )

        previous = self.build_period(
            previous_items
        )

        recent = self.build_period(
            recent_items
        )

        sufficient = self.has_sufficient_evidence(
            previous,
            recent,
        )

        change = None

        if not observations:
            direction = TrendDirection.NOT_OBSERVED

        elif not sufficient:
            direction = (
                TrendDirection.INSUFFICIENT_EVIDENCE
            )

        else:
            change = (
                recent.correct_uses
                / recent.confirmed_uses
                - previous.correct_uses
                / previous.confirmed_uses
            ) * 100

            change = round(change, 2)

            direction = self.classify(change)

        explanation = self.EXPLANATIONS[direction]

        if assessment_mismatch:
            explanation += (
                " Bazı analizlerde raporlanan kullanımlarla "
                "doğrulanmış gözlemler arasında uyuşmazlık "
                "bulunduğundan sonuç ihtiyatla yorumlanmalıdır."
            )

        return TopicTrend(
            topic_id=topic_id,
            topic_name=topic_name,
            direction=direction,
            observations=observations,
            previous_period=previous,
            recent_period=recent,
            accuracy_change=change,
            sufficient_evidence=sufficient,
            assessment_mismatch=assessment_mismatch,
            explanation_tr=explanation,
        )

    def build_report(self, profile=None):
        if profile is None:
            profile = self.profiles.build_profile()

        observations = {
            topic.topic_id: []
            for topic in profile.topics
        }

        warnings = list(profile.warnings)

        seen_sessions = set()

        for session in profile.sessions:
            if session.session_id in seen_sessions:
                continue

            seen_sessions.add(session.session_id)

            try:
                record = self.analyses.get_analysis(
                    session.session_id,
                    version=session.analysis_version,
                )

            except (OSError, ValueError):
                warnings.append(
                    f"Analysis unavailable: "
                    f"{session.session_id}"
                )

                continue

            if (
                record is None
                or record.session_id != session.session_id
            ):
                warnings.append(
                    f"Invalid analysis: "
                    f"{session.session_id}"
                )

                continue

            learning_data = record.learning_data

            if (
                learning_data is None
                or learning_data.version != "1.1"
            ):
                warnings.append(
                    f"Compatible learning data unavailable: "
                    f"{session.session_id}"
                )

                continue

            for statistics in (
                learning_data.topic_statistics
            ):
                if statistics.topic_id not in observations:
                    continue

                if statistics.confirmed_uses == 0:
                    continue

                observations[statistics.topic_id].append(
                    SessionTopicObservation(
                        session_id=session.session_id,
                        started_at=session.started_at,
                        correct_uses=statistics.correct_uses,
                        incorrect_uses=statistics.incorrect_uses,
                    )
                )

        trends = [
            self.evaluate_topic(
                topic.topic_id,
                topic.topic_name,
                observations[topic.topic_id],
                assessment_mismatch=(
                    topic.has_assessment_mismatches
                ),
            )
            for topic in profile.topics
        ]

        return LearningTrendReport(
            generated_at=datetime.now(
                timezone.utc
            ).isoformat(),
            topics=trends,
            warnings=list(dict.fromkeys(warnings)),
        )

    def get_summary(self, report=None):
        if report is None:
            report = self.build_report()

        by_direction = {
            direction.value: 0
            for direction in TrendDirection
        }

        for topic in report.topics:
            by_direction[topic.direction.value] += 1

        return {
            "total_topics": len(report.topics),
            "by_direction": by_direction,
            "sufficient_evidence_topics": sum(
                topic.sufficient_evidence
                for topic in report.topics
            ),
            "assessment_mismatch_topics": sum(
                topic.assessment_mismatch
                for topic in report.topics
            ),
            "warnings": report.warnings,
        }


learning_trend = LearningTrendService()