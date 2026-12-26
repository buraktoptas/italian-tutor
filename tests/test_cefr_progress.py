from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.models.analysis import CEFRLevel
from backend.models.cefr_progress import (
    EstimateStatus,
    SkillObservation,
    SkillType,
)
from backend.services.cefr_progress import (
    CEFRProgressService,
)


@pytest.fixture
def service():
    return CEFRProgressService()


def make_observation(
    number,
    level=CEFRLevel.B1,
    skill=SkillType.GRAMMAR,
    score=70,
    confidence=0.8,
    duration=300,
    audio=True,
    version=1,
):
    return SkillObservation(
        session_id=f"session-{number}",
        analysis_version=version,
        started_at=(
            f"2026-12-{number:02d}T10:00:00+00:00"
        ),
        duration_seconds=duration,
        skill=skill,
        estimated_level=level,
        score=score,
        confidence=confidence,
        audio_analyzed=audio,
        model="test-model",
    )


def evaluate(service, *observations):
    return service.evaluate_skill(
        SkillType.GRAMMAR,
        list(observations),
    )


def test_no_observations(service):
    result = evaluate(service)

    assert result.status == EstimateStatus.UNAVAILABLE
    assert result.estimated_level is None


def test_single_observation_provisional(service):
    result = evaluate(
        service,
        make_observation(1),
    )

    assert result.status == EstimateStatus.PROVISIONAL
    assert result.provisional_level == CEFRLevel.B1
    assert result.estimated_level is None


def test_two_sessions_provisional(service):
    result = evaluate(
        service,
        make_observation(1),
        make_observation(2),
    )

    assert result.status == EstimateStatus.PROVISIONAL


def test_insufficient_duration(service):
    result = evaluate(
        service,
        make_observation(1, duration=120),
        make_observation(2, duration=120),
        make_observation(3, duration=120),
    )

    assert result.status == EstimateStatus.PROVISIONAL
    assert result.evaluated_seconds == 360


def test_consistent_level(service):
    result = evaluate(
        service,
        make_observation(1),
        make_observation(2),
        make_observation(3),
    )

    assert result.status == EstimateStatus.CONSISTENT
    assert result.estimated_level == CEFRLevel.B1
    assert result.provisional_level is None


def test_exact_minimum_duration(service):
    result = evaluate(
        service,
        *[
            make_observation(i, duration=200)
            for i in range(1, 4)
        ],
    )

    assert result.evaluated_seconds == 600
    assert result.status == EstimateStatus.CONSISTENT


def test_adjacent_level_agreement(service):
    result = evaluate(
        service,
        make_observation(1, CEFRLevel.A2),
        make_observation(2, CEFRLevel.B1),
        make_observation(3, CEFRLevel.B1),
    )

    assert result.status == EstimateStatus.CONSISTENT
    assert result.estimated_level == CEFRLevel.B1


def test_equal_level_distribution(service):
    result = evaluate(
        service,
        make_observation(1, CEFRLevel.A2),
        make_observation(2, CEFRLevel.A2),
        make_observation(3, CEFRLevel.B1),
        make_observation(4, CEFRLevel.B1),
    )

    assert result.status == EstimateStatus.INCONSISTENT
    assert result.estimated_level is None


def test_wide_level_spread(service):
    result = evaluate(
        service,
        make_observation(1, CEFRLevel.A1),
        make_observation(2, CEFRLevel.B1),
        make_observation(3, CEFRLevel.B1),
        make_observation(4, CEFRLevel.B1),
    )

    assert result.status == EstimateStatus.INCONSISTENT


def test_low_confidence_excluded(service):
    result = evaluate(
        service,
        make_observation(
            1,
            confidence=0.59,
        ),
    )

    assert result.status == EstimateStatus.UNAVAILABLE


def test_minimum_confidence_accepted(service):
    result = evaluate(
        service,
        make_observation(
            1,
            confidence=0.6,
        ),
    )

    assert result.status == EstimateStatus.PROVISIONAL


def test_short_session_excluded(service):
    result = evaluate(
        service,
        make_observation(
            1,
            duration=30,
        ),
    )

    assert result.status == EstimateStatus.UNAVAILABLE


def test_median_score(service):
    result = evaluate(
        service,
        make_observation(1, score=50),
        make_observation(2, score=95),
        make_observation(3, score=70),
    )

    assert result.median_score == 70


def test_median_model_confidence(service):
    result = evaluate(
        service,
        make_observation(1, confidence=0.7),
        make_observation(2, confidence=0.9),
        make_observation(3, confidence=0.8),
    )

    assert result.median_model_confidence == 0.8


def test_recent_observation_limit(service):
    result = evaluate(
        service,
        *[
            make_observation(i)
            for i in range(1, 9)
        ],
    )

    assert result.total_observations == 8
    assert len(result.observations) == 5

    assert result.observations[0].session_id == (
        "session-4"
    )


def test_duplicate_session_not_counted(service):
    observation = make_observation(1)

    result = evaluate(
        service,
        observation,
        observation,
    )

    assert result.total_observations == 1


def test_latest_analysis_version_preserved(service):
    result = evaluate(
        service,
        make_observation(
            1,
            level=CEFRLevel.A2,
            version=1,
        ),
        make_observation(
            1,
            level=CEFRLevel.B1,
            version=2,
        ),
    )

    assert result.total_observations == 1
    assert result.provisional_level == CEFRLevel.B1

    assert result.observations[0].analysis_version == 2


def test_skill_mismatch_excluded(service):
    result = evaluate(
        service,
        make_observation(
            1,
            skill=SkillType.VOCABULARY,
        ),
    )

    assert result.status == EstimateStatus.UNAVAILABLE


@pytest.mark.parametrize(
    "skill",
    [
        SkillType.PRONUNCIATION,
        SkillType.FLUENCY,
    ],
)
def test_audio_required_skills(service, skill):
    result = service.evaluate_skill(
        skill,
        [
            make_observation(
                1,
                skill=skill,
                audio=False,
            )
        ],
    )

    assert result.status == EstimateStatus.UNAVAILABLE


def test_grammar_without_audio(service):
    result = evaluate(
        service,
        make_observation(1, audio=False),
    )

    assert result.status == EstimateStatus.PROVISIONAL


def make_session(
    number=1,
    version=1,
    duration=300,
):
    return SimpleNamespace(
        session_id=f"session-{number}",
        analysis_version=version,
        started_at=(
            f"2026-12-{number:02d}T10:00:00+00:00"
        ),
        duration_seconds=duration,
    )


def make_record(
    session_id="session-1",
    audio=True,
):
    skill_assessment = SimpleNamespace(
        estimated_level=CEFRLevel.B1,
        confidence=0.8,
        score=70,
    )

    assessment = SimpleNamespace(
        estimated_level=CEFRLevel.B1,
        confidence=0.8,
        grammar=skill_assessment,
        vocabulary=skill_assessment,
        naturalness=skill_assessment,
        pronunciation=skill_assessment,
        fluency=skill_assessment,
        comprehension=skill_assessment,
    )

    return SimpleNamespace(
        session_id=session_id,
        model="test-model",
        audio_analyzed=audio,
        result=SimpleNamespace(
            assessment=assessment,
        ),
    )


def make_profile(*sessions):
    return SimpleNamespace(
        sessions=list(sessions),
        warnings=[],
    )


def test_overall_extraction(service):
    observation = service.extract_observation(
        make_record(),
        make_session(),
        SkillType.OVERALL,
    )

    assert observation.estimated_level == CEFRLevel.B1
    assert observation.score is None


def test_skill_extraction(service):
    observation = service.extract_observation(
        make_record(),
        make_session(),
        SkillType.GRAMMAR,
    )

    assert observation.score == 70
    assert observation.confidence == 0.8


def test_unavailable_skill_score_excluded(service):
    record = make_record()

    record.result.assessment.grammar.score = None

    observation = service.extract_observation(
        record,
        make_session(),
        SkillType.GRAMMAR,
    )

    assert observation is None


def test_missing_level_excluded(service):
    record = make_record()

    record.result.assessment.grammar.estimated_level = None

    observation = service.extract_observation(
        record,
        make_session(),
        SkillType.GRAMMAR,
    )

    assert observation is None


def test_pronunciation_extraction_without_audio(
    service,
):
    observation = service.extract_observation(
        make_record(audio=False),
        make_session(),
        SkillType.PRONUNCIATION,
    )

    assert observation is None


def test_empty_report(service):
    report = service.build_report(make_profile())

    assert len(report.skills) == 6

    assert report.overall.status == (
        EstimateStatus.UNAVAILABLE
    )


def test_build_report():
    analyses = Mock()

    analyses.get_analysis.return_value = make_record()

    service = CEFRProgressService(
        analyses=analyses,
    )

    report = service.build_report(
        make_profile(make_session(version=2))
    )

    analyses.get_analysis.assert_called_once_with(
        "session-1",
        version=2,
    )

    assert report.overall.provisional_level == CEFRLevel.B1

    assert len(report.skills) == 6

    assert (
        report.get_skill(SkillType.GRAMMAR)
        .median_score == 70
    )


def test_missing_analysis_warning():
    analyses = Mock()

    analyses.get_analysis.side_effect = FileNotFoundError

    service = CEFRProgressService(
        analyses=analyses,
    )

    report = service.build_report(
        make_profile(make_session())
    )

    assert len(report.warnings) == 1


def test_summary_structure():
    analyses = Mock()

    analyses.get_analysis.return_value = make_record()

    service = CEFRProgressService(
        analyses=analyses,
    )

    report = service.build_report(
        make_profile(make_session())
    )

    summary = service.get_summary(report)

    assert summary["overall"]["status"] == "provisional"
    assert len(summary["skills"]) == 6

    assert (
        summary["skills"]["grammar"]["median_score"]
        == 70
    )


def test_full_consistent_report():
    analyses = Mock()

    analyses.get_analysis.side_effect = [
        make_record("session-1"),
        make_record("session-2"),
        make_record("session-3"),
    ]

    service = CEFRProgressService(
        analyses=analyses,
    )

    report = service.build_report(
        make_profile(
            make_session(1),
            make_session(2),
            make_session(3),
        )
    )

    assert report.overall.estimated_level == CEFRLevel.B1

    assert all(
        item.status == EstimateStatus.CONSISTENT
        for item in report.skills
    )