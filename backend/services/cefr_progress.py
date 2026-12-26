from collections import Counter
from datetime import datetime, timezone
from statistics import median

from ..models.analysis import CEFRLevel
from ..models.cefr_progress import (
    CEFRProgressReport,
    EstimateStatus,
    SkillLevelEstimate,
    SkillObservation,
    SkillType,
)
from .analysis_storage import analysis_storage
from .learner_profile import learner_profile


class CEFRProgressService:
    MAX_RECENT_OBSERVATIONS = 5

    MIN_SESSIONS = 3

    MIN_SESSION_SECONDS = 60

    MIN_EVALUATED_SECONDS = 600

    MIN_MODEL_CONFIDENCE = 0.6

    AUDIO_REQUIRED_SKILLS = {
        SkillType.PRONUNCIATION,
        SkillType.FLUENCY,
    }

    LEVEL_ORDER = {
        level: index
        for index, level in enumerate(CEFRLevel)
    }

    EXPLANATIONS = {
        EstimateStatus.UNAVAILABLE: (
            "Bu beceri için uygun değerlendirme "
            "henüz bulunmuyor."
        ),
        EstimateStatus.PROVISIONAL: (
            "Mevcut konuşmalar geçici bir seviye "
            "tahmini sağlıyor. Daha fazla konuşma gerekiyor."
        ),
        EstimateStatus.INCONSISTENT: (
            "Konuşmalardaki seviye tahminleri yeterince "
            "tutarlı değil. Tek bir seviye belirlenemiyor."
        ),
        EstimateStatus.CONSISTENT: (
            "Son uygun konuşmalardaki seviye "
            "tahminleri yeterince tutarlı."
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

    def extract_observation(
        self,
        record,
        session,
        skill,
    ):
        if (
            session.duration_seconds
            < self.MIN_SESSION_SECONDS
        ):
            return None

        if (
            skill in self.AUDIO_REQUIRED_SKILLS
            and not record.audio_analyzed
        ):
            return None

        assessment = record.result.assessment

        if skill == SkillType.OVERALL:
            level = assessment.estimated_level
            confidence = assessment.confidence
            score = None

        else:
            skill_assessment = getattr(
                assessment,
                skill.value,
            )

            level = skill_assessment.estimated_level
            confidence = skill_assessment.confidence
            score = skill_assessment.score

            if score is None:
                return None

        if (
            level is None
            or confidence < self.MIN_MODEL_CONFIDENCE
        ):
            return None

        return SkillObservation(
            session_id=session.session_id,
            analysis_version=session.analysis_version,
            started_at=session.started_at,
            duration_seconds=session.duration_seconds,
            skill=skill,
            estimated_level=level,
            score=score,
            confidence=confidence,
            audio_analyzed=record.audio_analyzed,
            model=record.model,
        )

    def get_agreement(self, observations):
        counts = Counter(
            item.estimated_level
            for item in observations
        )

        level, count = counts.most_common(1)[0]

        agreement = count / len(observations)

        level_positions = [
            self.LEVEL_ORDER[item.estimated_level]
            for item in observations
        ]

        level_spread = (
            max(level_positions)
            - min(level_positions)
        )

        consistent = (
            count * 3 >= len(observations) * 2
            and level_spread <= 1
        )

        return level, agreement, consistent

    def evaluate_skill(self, skill, observations):
        unique = {}

        for item in sorted(
            observations,
            key=lambda item: (
                item.started_at,
                item.session_id,
                item.analysis_version,
            ),
        ):
            if item.skill != skill:
                continue

            if (
                item.confidence
                < self.MIN_MODEL_CONFIDENCE
            ):
                continue

            if (
                item.duration_seconds
                < self.MIN_SESSION_SECONDS
            ):
                continue

            if (
                skill in self.AUDIO_REQUIRED_SKILLS
                and not item.audio_analyzed
            ):
                continue

            unique[item.session_id] = item

        eligible = sorted(
            unique.values(),
            key=lambda item: (
                item.started_at,
                item.session_id,
            ),
        )

        recent = eligible[
            -self.MAX_RECENT_OBSERVATIONS:
        ]

        if not recent:
            return SkillLevelEstimate(
                skill=skill,
                status=EstimateStatus.UNAVAILABLE,
                explanation_tr=self.EXPLANATIONS[
                    EstimateStatus.UNAVAILABLE
                ],
            )

        seconds = sum(
            item.duration_seconds
            for item in recent
        )

        level, agreement, consistent = (
            self.get_agreement(recent)
        )

        enough_evidence = (
            len(recent) >= self.MIN_SESSIONS
            and seconds >= self.MIN_EVALUATED_SECONDS
        )

        estimated_level = None
        provisional_level = None

        if not consistent:
            status = EstimateStatus.INCONSISTENT

        elif not enough_evidence:
            status = EstimateStatus.PROVISIONAL
            provisional_level = level

        else:
            status = EstimateStatus.CONSISTENT
            estimated_level = level

        scores = [
            item.score
            for item in recent
            if item.score is not None
        ]

        return SkillLevelEstimate(
            skill=skill,
            status=status,
            estimated_level=estimated_level,
            provisional_level=provisional_level,
            median_score=(
                round(median(scores), 2)
                if scores
                else None
            ),
            median_model_confidence=round(
                median(
                    item.confidence
                    for item in recent
                ),
                2,
            ),
            agreement=round(agreement, 4),
            total_observations=len(eligible),
            evaluated_seconds=round(seconds, 3),
            observations=recent,
            explanation_tr=self.EXPLANATIONS[status],
        )

    def get_conversation_level(self, estimate):
        if estimate.estimated_level is not None:
            return estimate.estimated_level

        if estimate.provisional_level is not None:
            return estimate.provisional_level

        observations = getattr(
            estimate,
            "observations",
            [],
        )

        levels = sorted(
            [
                item.estimated_level
                for item in observations
            ],
            key=lambda level: self.LEVEL_ORDER[level],
        )

        if not levels:
            return None

        return levels[
            (len(levels) - 1) // 2
        ]

    def build_report(self, profile=None):
        if profile is None:
            profile = self.profiles.build_profile()

        observations = {
            skill: []
            for skill in SkillType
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

            for skill in SkillType:
                observation = self.extract_observation(
                    record,
                    session,
                    skill,
                )

                if observation is not None:
                    observations[skill].append(
                        observation
                    )

        estimates = {
            skill: self.evaluate_skill(
                skill,
                observations[skill],
            )
            for skill in SkillType
        }

        return CEFRProgressReport(
            generated_at=datetime.now(
                timezone.utc
            ).isoformat(),
            overall=estimates[SkillType.OVERALL],
            skills=[
                estimates[skill]
                for skill in SkillType
                if skill != SkillType.OVERALL
            ],
            warnings=list(dict.fromkeys(warnings)),
        )

    def get_summary(self, report=None):
        if report is None:
            report = self.build_report()

        return {
            "overall": {
                "status": report.overall.status.value,
                "estimated_level": (
                    report.overall.estimated_level
                ),
                "provisional_level": (
                    report.overall.provisional_level
                ),
                "agreement": report.overall.agreement,
                "evaluated_seconds": (
                    report.overall.evaluated_seconds
                ),
                "total_observations": (
                    report.overall.total_observations
                ),
            },
            "skills": {
                item.skill.value: {
                    "status": item.status.value,
                    "estimated_level": item.estimated_level,
                    "provisional_level": (
                        item.provisional_level
                    ),
                    "median_score": item.median_score,
                    "agreement": item.agreement,
                    "total_observations": (
                        item.total_observations
                    ),
                    "evaluated_seconds": (
                        item.evaluated_seconds
                    ),
                }
                for item in report.skills
            },
            "warnings": report.warnings,
        }


cefr_progress = CEFRProgressService()