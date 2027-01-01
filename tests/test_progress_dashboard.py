from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from backend.services.progress_dashboard import (
    ProgressDashboardService,
)


NOW = datetime(
    2027,
    1,
    1,
    12,
    0,
    tzinfo=timezone.utc,
)

TODAY = date(2027, 1, 1)


@pytest.fixture
def service():
    return ProgressDashboardService(
        clock=lambda: NOW
    )


def create_session(
    ended_at=NOW.isoformat(),
    duration=300,
    status="completed",
):
    return {
        "status": status,
        "duration_seconds": duration,
        "ended_at": ended_at,
    }


def create_spoken_attempt(
    exercise_type,
    created_at=NOW.isoformat(),
):
    return SimpleNamespace(
        created_at=created_at,

        task=SimpleNamespace(
            exercise_type=exercise_type
        ),
    )


def create_activity(
    service,
    sessions=None,
    spoken=None,
    vocabulary=None,
    written=None,
):
    return service.build_activity(
        today=TODAY,
        sessions=sessions or [],
        spoken_attempts=spoken or [],
        vocabulary_states=vocabulary or [],
        written_attempts=written or [],
    )["days"]


def test_empty_activity(service):
    activity = create_activity(service)

    assert activity == {}

    period = service.build_period(
        activity,
        TODAY,
        7,
    )

    assert period["active_days"] == 0

    assert len(period["timeline"]) == 7

    assert (
        period["totals"]["conversation_seconds"]
        == 0
    )


def test_local_date(service):
    value = datetime(
        2026,
        12,
        31,
        23,
        30,
        tzinfo=timezone.utc,
    )

    assert service.get_date(value) == TODAY


def test_conversation_totals(service):
    activity = create_activity(
        service,
        sessions=[
            create_session(duration=300),
            create_session(duration=600),
        ],
    )

    day = activity[TODAY]

    assert day["conversation_sessions"] == 2

    assert day["conversation_seconds"] == 900


def test_active_session_excluded(service):
    activity = create_activity(
        service,
        sessions=[
            create_session(
                status="in_progress"
            )
        ],
    )

    assert activity == {}


def test_future_session_excluded(service):
    activity = create_activity(
        service,
        sessions=[
            create_session(
                ended_at="2027-01-02T10:00:00+00:00"
            )
        ],
    )

    assert activity == {}


def test_conversation_goal(service):
    activity = create_activity(
        service,
        sessions=[
            create_session(duration=900)
        ],
    )

    period = service.build_period(
        activity,
        TODAY,
        7,
    )

    assert period["conversation_goal_days"] == 1

    assert (
        period["timeline"][-1]
        ["conversation_goal_completed"]
    )


@pytest.mark.parametrize(
    "exercise_type,field",
    [
        (
            "pronunciation",
            "pronunciation_attempts",
        ),
        (
            "shadowing",
            "shadowing_attempts",
        ),
        (
            "oral_response",
            "oral_response_attempts",
        ),
    ],
)
def test_spoken_activity(
    service,
    exercise_type,
    field,
):
    activity = create_activity(
        service,
        spoken=[
            create_spoken_attempt(
                exercise_type
            )
        ],
    )

    assert activity[TODAY][field] == 1


def test_vocabulary_activity(service):
    state = SimpleNamespace(
        reviews=[
            SimpleNamespace(
                reviewed_at=NOW
            ),
            SimpleNamespace(
                reviewed_at=NOW
            ),
        ]
    )

    activity = create_activity(
        service,
        vocabulary=[state],
    )

    assert (
        activity[TODAY]["vocabulary_reviews"]
        == 2
    )


def test_written_activity(service):
    attempts = [
        SimpleNamespace(
            submitted_at=NOW.isoformat()
        ),
        SimpleNamespace(
            submitted_at=NOW.isoformat()
        ),
    ]

    activity = create_activity(
        service,
        written=attempts,
    )

    assert (
        activity[TODAY]["written_attempts"]
        == 2
    )


def test_multiple_activities_one_active_day(
    service,
):
    activity = create_activity(
        service,
        sessions=[
            create_session()
        ],
        spoken=[
            create_spoken_attempt(
                "shadowing"
            )
        ],
        written=[
            SimpleNamespace(
                submitted_at=NOW.isoformat()
            )
        ],
    )

    period = service.build_period(
        activity,
        TODAY,
        7,
    )

    assert period["active_days"] == 1


def test_period_boundary(service):
    activity = create_activity(
        service,
        sessions=[
            create_session(
                ended_at="2026-12-26T12:00:00+00:00",
                duration=300,
            ),
            create_session(
                ended_at="2026-12-25T12:00:00+00:00",
                duration=900,
            ),
        ],
    )

    period = service.build_period(
        activity,
        TODAY,
        7,
    )

    assert (
        period["start_date"]
        == "2026-12-26"
    )

    assert (
        period["totals"]["conversation_seconds"]
        == 300
    )


def test_current_streak(service):
    activity = create_activity(
        service,
        sessions=[
            create_session(
                ended_at=f"{day}T12:00:00+00:00"
            )
            for day in [
                "2026-12-30",
                "2026-12-31",
                "2027-01-01",
            ]
        ],
    )

    result = service.calculate_streaks(
        activity,
        TODAY,
    )

    assert result["current_streak_days"] == 3

    assert result["longest_streak_days"] == 3

    assert result["active_today"] is True


def test_yesterday_streak_preserved(service):
    activity = create_activity(
        service,
        sessions=[
            create_session(
                ended_at="2026-12-31T12:00:00+00:00"
            )
        ],
    )

    result = service.calculate_streaks(
        activity,
        TODAY,
    )

    assert (
        result["current_streak_days"]
        == 1
    )

    assert result["active_today"] is False


def test_broken_streak(service):
    activity = create_activity(
        service,
        sessions=[
            create_session(
                ended_at="2026-12-29T12:00:00+00:00"
            )
        ],
    )

    result = service.calculate_streaks(
        activity,
        TODAY,
    )

    assert result["current_streak_days"] == 0

    assert result["longest_streak_days"] == 1


def create_pronunciation_attempt(
    attempt_id,
    word,
    score,
    observed_at,
    status="assessed",
):
    return SimpleNamespace(
        attempt_id=attempt_id,
        reference_text_it=word,
        score=score,
        observed_at=observed_at,
        status=status,
        confidence=0.9,
    )


def test_pronunciation_comparison(service):
    memory = SimpleNamespace(
        practice_attempts=[
            create_pronunciation_attempt(
                "attempt-1",
                "famiglia",
                70,
                "2026-12-28T12:00:00+00:00",
            ),
            create_pronunciation_attempt(
                "attempt-2",
                "famiglia",
                85,
                "2027-01-01T12:00:00+00:00",
            ),
        ]
    )

    result = (
        service.build_pronunciation_history(
            memory
        )
    )

    assert len(result) == 1

    word = result[0]

    assert word["attempt_count"] == 2

    assert word["first_score"] == 70

    assert word["latest_score"] == 85

    assert word["score_change"] == 15


def test_single_pronunciation_observation(service):
    memory = SimpleNamespace(
        practice_attempts=[
            create_pronunciation_attempt(
                "attempt-1",
                "aglio",
                75,
                NOW.isoformat(),
            )
        ]
    )

    word = (
        service.build_pronunciation_history(
            memory
        )[0]
    )

    assert word["score_change"] is None


def test_pending_pronunciation_excluded(service):
    memory = SimpleNamespace(
        practice_attempts=[
            create_pronunciation_attempt(
                "attempt-1",
                "aglio",
                None,
                NOW.isoformat(),
                status="pending",
            )
        ]
    )

    assert (
        service.build_pronunciation_history(
            memory
        )
        == []
    )