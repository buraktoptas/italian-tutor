from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from backend.models.exercise import (
    ExerciseResultStatus,
)
from backend.models.lesson import (
    LessonExercise,
)
from backend.services.exercise_service import (
    ExerciseService,
)


TOPIC_ID = "adverbial_constructions"


@pytest.fixture
def multiple_choice():
    return LessonExercise(
        exercise_type="multiple_choice",
        instruction_tr="Doğru cevabı seç.",
        question="Lo faccio ___ automatico.",
        options=[
            "in",
            "di",
            "da",
            "su",
        ],
        answers=["in"],
        explanation_tr="In automatico doğru kalıptır.",
    )


@pytest.fixture
def fill_blank():
    return LessonExercise(
        exercise_type="fill_in_the_blank",
        instruction_tr="Boşluğu doldur.",
        question="Parla ___.",
        answers=[
            "con calma",
            "tranquillamente",
        ],
        explanation_tr="Her iki ifade de kullanılabilir.",
    )


@pytest.fixture
def sentence():
    return LessonExercise(
        exercise_type="sentence_production",
        instruction_tr="İtalyancaya çevir.",
        question="Sessizce çalışıyoruz.",
        answers=[
            "Lavoriamo in silenzio.",
            "Stiamo lavorando in silenzio.",
        ],
        explanation_tr="In silenzio sessizce demektir.",
    )


@pytest.fixture
def lesson(
    multiple_choice,
    fill_blank,
    sentence,
):
    return SimpleNamespace(
        lesson_id=str(uuid4()),
        content=SimpleNamespace(
            exercises=[
                multiple_choice,
                fill_blank,
                sentence,
            ],
        ),
    )


@pytest.fixture
def service(tmp_path, lesson):
    lessons = MagicMock()

    lessons.get_lesson.return_value = lesson

    return ExerciseService(
        lessons=lessons,
        base_dir=tmp_path,
    )


def test_correct_multiple_choice(
    service,
    multiple_choice,
):
    assert service.evaluate(
        multiple_choice,
        "in",
    ) == ExerciseResultStatus.CORRECT


def test_incorrect_multiple_choice(
    service,
    multiple_choice,
):
    assert service.evaluate(
        multiple_choice,
        "di",
    ) == ExerciseResultStatus.INCORRECT


def test_invalid_multiple_choice(
    service,
    multiple_choice,
):
    with pytest.raises(ValueError):
        service.evaluate(
            multiple_choice,
            "con",
        )


@pytest.mark.parametrize(
    "answer",
    [
        "IN",
        "In",
        " in ",
        "  IN  ",
    ],
)
def test_case_and_whitespace(
    service,
    multiple_choice,
    answer,
):
    assert service.evaluate(
        multiple_choice,
        answer,
    ) == ExerciseResultStatus.CORRECT


def test_correct_fill_blank(
    service,
    fill_blank,
):
    assert service.evaluate(
        fill_blank,
        "con calma",
    ) == ExerciseResultStatus.CORRECT


def test_alternative_fill_blank(
    service,
    fill_blank,
):
    assert service.evaluate(
        fill_blank,
        "tranquillamente",
    ) == ExerciseResultStatus.CORRECT


def test_unlisted_fill_blank_requires_review(
    service,
    fill_blank,
):
    assert service.evaluate(
        fill_blank,
        "lentamente",
    ) == ExerciseResultStatus.NEEDS_REVIEW


def test_matching_sentence(
    service,
    sentence,
):
    assert service.evaluate(
        sentence,
        "Lavoriamo in silenzio.",
    ) == ExerciseResultStatus.CORRECT


def test_sentence_without_period(
    service,
    sentence,
):
    assert service.evaluate(
        sentence,
        "Lavoriamo in silenzio",
    ) == ExerciseResultStatus.CORRECT


def test_alternative_sentence_requires_review(
    service,
    sentence,
):
    assert service.evaluate(
        sentence,
        "Lavoriamo senza fare rumore.",
    ) == ExerciseResultStatus.NEEDS_REVIEW


def test_multiple_spaces_normalized(service):
    assert service.normalize_answer(
        "con    calma"
    ) == "con calma"


def test_apostrophe_normalized(service):
    assert service.normalize_answer(
        "l’italiano"
    ) == "l'italiano"


def test_accent_preserved(service):
    assert service.normalize_answer(
        "è"
    ) != service.normalize_answer(
        "e"
    )


@pytest.mark.parametrize(
    "answer",
    ["", " ", "\n", None],
)
def test_invalid_answer(
    service,
    multiple_choice,
    answer,
):
    with pytest.raises(ValueError):
        service.evaluate(
            multiple_choice,
            answer,
        )


def test_answer_length_limit(
    service,
    multiple_choice,
):
    with pytest.raises(ValueError):
        service.evaluate(
            multiple_choice,
            "a" * 2001,
        )


def test_submit_and_save(service, lesson):
    attempt = service.submit_answer(
        TOPIC_ID,
        lesson.lesson_id,
        0,
        "in",
    )

    assert attempt.is_correct is True

    attempts = service.get_attempts(
        TOPIC_ID,
        lesson.lesson_id,
    )

    assert len(attempts) == 1

    assert attempts[0] == attempt


@pytest.mark.parametrize(
    "index",
    [-1, 3, 100, True, 1.5],
)
def test_invalid_index(
    service,
    lesson,
    index,
):
    with pytest.raises(ValueError):
        service.submit_answer(
            TOPIC_ID,
            lesson.lesson_id,
            index,
            "in",
        )


def test_missing_lesson(
    service,
    lesson,
):
    service.lessons.get_lesson.return_value = None

    with pytest.raises(
        ValueError,
        match="Lesson not found",
    ):
        service.submit_answer(
            TOPIC_ID,
            lesson.lesson_id,
            0,
            "in",
        )


def test_empty_progress(service, lesson):
    progress = service.get_progress(
        TOPIC_ID,
        lesson.lesson_id,
    )

    assert progress["total_exercises"] == 3
    assert progress["attempted_exercises"] == 0
    assert progress["accuracy"] is None
    assert not progress["all_answered"]


def test_progress_after_correct_answer(
    service,
    lesson,
):
    service.submit_answer(
        TOPIC_ID,
        lesson.lesson_id,
        0,
        "in",
    )

    progress = service.get_progress(
        TOPIC_ID,
        lesson.lesson_id,
    )

    assert progress["correct_exercises"] == 1
    assert progress["accuracy"] == 100
    assert progress["completion_percentage"] == 33.33


def test_retry_does_not_inflate_progress(
    service,
    lesson,
):
    service.submit_answer(
        TOPIC_ID,
        lesson.lesson_id,
        0,
        "di",
    )

    service.submit_answer(
        TOPIC_ID,
        lesson.lesson_id,
        0,
        "in",
    )

    progress = service.get_progress(
        TOPIC_ID,
        lesson.lesson_id,
    )

    assert progress["total_attempts"] == 2

    assert progress["attempted_exercises"] == 1

    assert progress["correct_exercises"] == 1

    assert progress["incorrect_exercises"] == 0


def test_uncertain_answer_not_counted_as_wrong(
    service,
    lesson,
):
    attempt = service.submit_answer(
        TOPIC_ID,
        lesson.lesson_id,
        2,
        "Lavoriamo senza fare rumore.",
    )

    assert attempt.is_correct is None

    progress = service.get_progress(
        TOPIC_ID,
        lesson.lesson_id,
    )

    assert progress["needs_review"] == 1
    assert progress["incorrect_exercises"] == 0
    assert progress["accuracy"] is None


def test_all_exercises_answered(service, lesson):
    for index, answer in [
        (0, "in"),
        (1, "con calma"),
        (2, "Lavoriamo in silenzio."),
    ]:
        service.submit_answer(
            TOPIC_ID,
            lesson.lesson_id,
            index,
            answer,
        )

    progress = service.get_progress(
        TOPIC_ID,
        lesson.lesson_id,
    )

    assert progress["all_answered"]
    assert progress["all_evaluated"]
    assert progress["accuracy"] == 100

    assert progress["completion_percentage"] == 100
    

def make_review(
    attempt,
    status=ExerciseResultStatus.CORRECT,
    confidence=0.95,
    grammar_correct=True,
    meaning_preserved=True,
    target_requirement_met=True,
):
    from backend.models.exercise import (
        ExerciseReviewRecord,
        ExerciseReviewResult,
    )

    return ExerciseReviewRecord(
        attempt_id=attempt.attempt_id,
        model="test-model",
        created_at="2026-01-01T00:00:00+00:00",
        prompt_version="1.0",
        result=ExerciseReviewResult(
            status=status,
            confidence=confidence,
            grammar_correct=grammar_correct,
            meaning_preserved=meaning_preserved,
            target_requirement_met=(
                target_requirement_met
            ),
            feedback_tr="Cevap değerlendirildi.",
        ),
        usage={
            "total_token_count": 500
        },
    )


def make_pending_attempt(service, lesson):
    return service.submit_answer(
        TOPIC_ID,
        lesson.lesson_id,
        2,
        "Lavoriamo senza fare rumore.",
    )


def test_ai_review_accepts_alternative(
    service,
    lesson,
):
    attempt = make_pending_attempt(
        service,
        lesson,
    )

    retry = MagicMock()

    retry.analyze.return_value = make_review(
        attempt
    )

    result = service.review_attempt(
        TOPIC_ID,
        lesson.lesson_id,
        attempt.attempt_id,
        retry_factory=MagicMock(
            return_value=retry
        ),
    )

    assert result.is_correct is True

    assert result.evaluation_method == "ai"

    assert result.review is not None

    assert result.answer == attempt.answer

    assert result.attempt_id == attempt.attempt_id

    retry.close.assert_called_once()


def test_ai_review_incorrect_answer(
    service,
    lesson,
):
    attempt = make_pending_attempt(
        service,
        lesson,
    )

    retry = MagicMock()

    retry.analyze.return_value = make_review(
        attempt,
        status=ExerciseResultStatus.INCORRECT,
        grammar_correct=False,
    )

    result = service.review_attempt(
        TOPIC_ID,
        lesson.lesson_id,
        attempt.attempt_id,
        retry_factory=MagicMock(
            return_value=retry
        ),
    )

    assert result.is_correct is False


def test_low_confidence_remains_unconfirmed(
    service,
    lesson,
):
    attempt = make_pending_attempt(
        service,
        lesson,
    )

    review = make_review(
        attempt,
        confidence=0.5,
    )

    assert service.get_review_status(
        review.result
    ) == ExerciseResultStatus.NEEDS_REVIEW


def test_correct_status_conflict(
    service,
    lesson,
):
    attempt = make_pending_attempt(
        service,
        lesson,
    )

    review = make_review(
        attempt,
        grammar_correct=False,
    )

    assert service.get_review_status(
        review.result
    ) == ExerciseResultStatus.NEEDS_REVIEW


def test_incorrect_status_requires_reason(
    service,
    lesson,
):
    attempt = make_pending_attempt(
        service,
        lesson,
    )

    review = make_review(
        attempt,
        status=ExerciseResultStatus.INCORRECT,
    )

    assert service.get_review_status(
        review.result
    ) == ExerciseResultStatus.NEEDS_REVIEW


def test_review_does_not_duplicate_attempt(
    service,
    lesson,
):
    attempt = make_pending_attempt(
        service,
        lesson,
    )

    retry = MagicMock()

    retry.analyze.return_value = make_review(
        attempt
    )

    service.review_attempt(
        TOPIC_ID,
        lesson.lesson_id,
        attempt.attempt_id,
        retry_factory=MagicMock(
            return_value=retry
        ),
    )

    progress = service.get_progress(
        TOPIC_ID,
        lesson.lesson_id,
    )

    assert progress["total_attempts"] == 1

    assert progress["correct_exercises"] == 1

    assert progress["needs_review"] == 0


def test_existing_review_skips_api(
    service,
    lesson,
):
    attempt = make_pending_attempt(
        service,
        lesson,
    )

    retry = MagicMock()

    retry.analyze.return_value = make_review(
        attempt
    )

    factory = MagicMock(
        return_value=retry
    )

    service.review_attempt(
        TOPIC_ID,
        lesson.lesson_id,
        attempt.attempt_id,
        retry_factory=factory,
    )

    service.review_attempt(
        TOPIC_ID,
        lesson.lesson_id,
        attempt.attempt_id,
        retry_factory=factory,
    )

    factory.assert_called_once()


def test_local_correct_answer_skips_api(
    service,
    lesson,
):
    attempt = service.submit_answer(
        TOPIC_ID,
        lesson.lesson_id,
        0,
        "in",
    )

    factory = MagicMock()

    result = service.review_attempt(
        TOPIC_ID,
        lesson.lesson_id,
        attempt.attempt_id,
        retry_factory=factory,
    )

    assert result == attempt

    factory.assert_not_called()


def test_failed_review_preserves_attempt(
    service,
    lesson,
):
    attempt = make_pending_attempt(
        service,
        lesson,
    )

    retry = MagicMock()

    retry.analyze.side_effect = RuntimeError(
        "API unavailable"
    )

    with pytest.raises(RuntimeError):
        service.review_attempt(
            TOPIC_ID,
            lesson.lesson_id,
            attempt.attempt_id,
            retry_factory=MagicMock(
                return_value=retry
            ),
        )

    result = service.get_attempt(
        TOPIC_ID,
        lesson.lesson_id,
        attempt.attempt_id,
    )

    assert result == attempt

    retry.close.assert_called_once()


def test_missing_attempt_rejected(
    service,
    lesson,
):
    with pytest.raises(
        ValueError,
        match="Exercise attempt not found",
    ):
        service.review_attempt(
            TOPIC_ID,
            lesson.lesson_id,
            str(uuid4()),
        )