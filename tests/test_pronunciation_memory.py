from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from backend.models.spoken_exercise import (
    SpokenExerciseTask,
)
from backend.models.spoken_review import (
    PronunciationFinding,
    SpokenReviewResult,
)
from backend.models.pronunciation_memory import (
    PronunciationSource,
)
from backend.services.pronunciation_memory import (
    PronunciationMemoryService,
)


@pytest.fixture
def service():
    errors = MagicMock()

    errors.build_memory.return_value = (
        SimpleNamespace(
            topics=[],
            warnings=[],
        )
    )

    storage = MagicMock()

    storage.list_attempts.return_value = []

    reviews = MagicMock()

    reviews.get_review.return_value = None

    return PronunciationMemoryService(
        errors=errors,
        storage=storage,
        reviews=reviews,
    )


def create_attempt(word="famiglia"):
    return SimpleNamespace(
        attempt_id=str(uuid4()),
        created_at=(
            "2026-12-28T12:00:00+00:00"
        ),
        task=SpokenExerciseTask(
            exercise_type="pronunciation",
            prompt_it="Ripeti.",
            instruction_tr="Tekrar et.",
            reference_text_it=word,
        ),
    )


def create_review(
    attempt,
    batch_id=None,
):
    return SimpleNamespace(
        attempt_id=attempt.attempt_id,
        batch_id=batch_id,
        result=SpokenReviewResult(
            status="assessed",
            confidence=0.9,
            pronunciation_score=75,
            feedback_tr="Telaffuz çalışılabilir.",
            pronunciation_findings=[
                PronunciationFinding(
                    word_it=(
                        attempt.task.reference_text_it
                    ),
                    issue_tr=(
                        "'gli' sesi için /ʎ/ hedeflenmeli."
                    ),
                    practice_it=(
                        attempt.task.reference_text_it
                    ),
                    confidence=0.9,
                )
            ],
        ),
    )


def test_empty_memory(service):
    summary = service.get_summary()

    assert summary["finding_count"] == 0

    assert (
        summary["practice_attempt_count"]
        == 0
    )


def test_legacy_finding_classification(
    service,
):
    attempt = create_attempt()

    review = create_review(attempt)

    finding = (
        review.result.pronunciation_findings[0]
    )

    topic_id, sound = (
        service.classify_finding(
            finding
        )
    )

    assert (
        topic_id
        == "pronunciation_palatal_consonants"
    )

    assert sound == "/ʎ/"


def test_canonical_topic_classification(
    service,
):
    finding = PronunciationFinding(
        word_it="notte",
        topic_id=(
            "pronunciation_double_consonants"
        ),
        target_sound="/tː/",
        issue_tr="Çift ünsüz çalışılabilir.",
        practice_it="notte",
        confidence=0.9,
    )

    topic_id, sound = (
        service.classify_finding(
            finding
        )
    )

    assert (
        topic_id
        == "pronunciation_double_consonants"
    )

    assert sound == "/tː/"


def test_unknown_topic_not_forced(
    service,
):
    finding = PronunciationFinding(
        word_it="casa",
        topic_id="unknown_topic",
        issue_tr="Telaffuz çalışılabilir.",
        practice_it="casa",
        confidence=0.9,
    )

    assert (
        service.classify_finding(finding)
        == (None, None)
    )


def test_pending_practice(service):
    attempt = create_attempt()

    service.storage.list_attempts.return_value = [
        attempt
    ]

    summary = service.get_summary()

    assert (
        summary["practice_attempt_count"]
        == 1
    )

    assert (
        summary["pending_practice_count"]
        == 1
    )

    assert summary["finding_count"] == 0


def test_assessed_practice(service):
    attempt = create_attempt()

    service.storage.list_attempts.return_value = [
        attempt
    ]

    service.reviews.get_review.return_value = (
        create_review(attempt)
    )

    memory = service.build_memory()

    assert len(memory.observations) == 1

    assert (
        memory.observations[0].source
        == PronunciationSource.EXERCISE
    )

    assert (
        memory.practice_attempts[0].score
        == 75
    )


def test_low_confidence_ignored(
    service,
):
    attempt = create_attempt()

    review = create_review(attempt)

    review.result.pronunciation_findings[
        0
    ].confidence = 0.4

    observations = (
        service.extract_exercise_observations(
            attempt,
            review,
        )
    )

    assert observations == []


def test_insufficient_evidence_ignored(
    service,
):
    attempt = create_attempt()

    review = create_review(attempt)

    from backend.models.spoken_review import (
        SpokenReviewStatus,
    )

    review.result.status = (
        SpokenReviewStatus.INSUFFICIENT_EVIDENCE
    )

    assert (
        service.extract_exercise_observations(
            attempt,
            review,
        )
        == []
    )


def test_batch_is_one_review_group(
    service,
):
    batch_id = str(uuid4())

    attempts = [
        create_attempt(word)
        for word in [
            "sbagliare",
            "famiglia",
            "aglio",
            "scegliere",
            "figlio",
        ]
    ]

    reviews_by_id = {
        attempt.attempt_id: create_review(
            attempt,
            batch_id,
        )
        for attempt in attempts
    }

    service.storage.list_attempts.return_value = (
        attempts
    )

    service.reviews.get_review.side_effect = (
        reviews_by_id.__getitem__
    )

    summary = service.get_summary()

    topic = summary["topics"][0]

    assert topic["exercise_findings"] == 5

    assert topic["exercise_review_groups"] == 1

    assert topic["conversation_findings"] == 0

    assert topic["conversation_sessions"] == 0

    assert len(topic["words"]) == 5


def test_separate_recordings_have_separate_groups(
    service,
):
    first = create_attempt()

    second = create_attempt()

    observations = (
        service.extract_exercise_observations(
            first,
            create_review(first),
        )
        + service.extract_exercise_observations(
            second,
            create_review(second),
        )
    )

    assert len({
        item.observation_group_id
        for item in observations
    }) == 2


def test_conversation_observation(service):
    occurrence = SimpleNamespace(
        category="pronunciation",
        confidence=0.9,
        attempt_id=str(uuid4()),
        session_id=str(uuid4()),
        observed_at="2026-12-28T12:00:00+00:00",
        topic_id=(
            "pronunciation_palatal_consonants"
        ),
        original="figlio",
        corrected="figlio",
        explanation_tr="Telaffuz çalışılabilir.",
    )

    service.errors.build_memory.return_value = (
        SimpleNamespace(
            topics=[
                SimpleNamespace(
                    topic_id=occurrence.topic_id,
                    occurrences=[occurrence],
                )
            ],
            warnings=[],
        )
    )

    summary = service.get_summary()

    topic = summary["topics"][0]

    assert topic["conversation_sessions"] == 1

    assert topic["conversation_findings"] == 1

    assert topic["exercise_findings"] == 0
    
@pytest.mark.parametrize(
    "notation,expected",
    [
        ("/ʎ/", "/ʎ/"),
        ("[ʎ]", "/ʎ/"),
        ("/ʎː/", "/ʎː/"),
        ("[ʎː]", "/ʎː/"),
    ],
)
def test_legacy_palatal_notations(
    service,
    notation,
    expected,
):
    finding = PronunciationFinding(
        word_it="famiglia",
        issue_tr=(
            f"'gli' sesi {notation} "
            "olarak telaffuz edilmeli."
        ),
        practice_it="famiglia",
        confidence=0.9,
    )

    assert service.classify_finding(
        finding
    ) == (
        "pronunciation_palatal_consonants",
        expected,
    )


@pytest.mark.parametrize(
    "notation,expected",
    [
        ("ʎ", "/ʎ/"),
        ("[ʎ]", "/ʎ/"),
        ("/ʎ/", "/ʎ/"),
        ("ʎː", "/ʎː/"),
        ("[ʎː]", "/ʎː/"),
        ("/ʎː/", "/ʎː/"),
        (" [ʎ] ", "/ʎ/"),
    ],
)
def test_explicit_palatal_target(
    service,
    notation,
    expected,
):
    finding = PronunciationFinding(
        word_it="figlio",
        target_sound=notation,
        issue_tr="Telaffuz çalışılabilir.",
        practice_it="figlio",
        confidence=0.9,
    )

    assert service.classify_finding(
        finding
    ) == (
        "pronunciation_palatal_consonants",
        expected,
    )


def test_canonical_palatal_sound_normalized(
    service,
):
    finding = PronunciationFinding(
        word_it="aglio",
        topic_id=(
            "pronunciation_palatal_consonants"
        ),
        target_sound="ʎ",
        issue_tr="Telaffuz çalışılabilir.",
        practice_it="aglio",
        confidence=0.9,
    )

    assert service.classify_finding(
        finding
    ) == (
        "pronunciation_palatal_consonants",
        "/ʎ/",
    )


def test_gli_without_phonetic_evidence(
    service,
):
    finding = PronunciationFinding(
        word_it="scegliere",
        issue_tr="Telaffuz geliştirilebilir.",
        practice_it="scegliere",
        confidence=0.9,
    )

    assert service.classify_finding(
        finding
    ) == (None, None)


def test_unrelated_word_not_classified(
    service,
):
    finding = PronunciationFinding(
        word_it="casa",
        issue_tr="[ʎ] sesi çalışılabilir.",
        practice_it="casa",
        confidence=0.9,
    )

    assert service.classify_finding(
        finding
    ) == (None, None)


def test_conflicting_explicit_target_not_forced(
    service,
):
    finding = PronunciationFinding(
        word_it="scegliere",
        target_sound="/ʃ/",
        issue_tr="Başlangıç sesi çalışılmalı.",
        practice_it="scegliere",
        confidence=0.9,
    )

    assert service.classify_finding(
        finding
    ) == (None, None)


def test_mixed_notation_batch_summary(
    service,
):
    batch_id = str(uuid4())

    words = [
        "aglio",
        "famiglia",
        "figlio",
        "sbagliare",
        "scegliere",
    ]

    notations = [
        "[ʎ]",
        "[ʎː]",
        "/ʎ/",
        "[ʎ]",
        "/ʎ/",
    ]

    attempts = [
        create_attempt(word)
        for word in words
    ]

    reviews_by_id = {}

    for attempt, notation in zip(
        attempts,
        notations,
    ):
        review = create_review(
            attempt,
            batch_id,
        )

        finding = (
            review.result.pronunciation_findings[0]
        )

        finding.issue_tr = (
            f"'gli' sesi için {notation} hedeflenmeli."
        )

        reviews_by_id[
            attempt.attempt_id
        ] = review

    service.storage.list_attempts.return_value = (
        attempts
    )

    service.reviews.get_review.side_effect = (
        reviews_by_id.__getitem__
    )

    summary = service.get_summary()

    assert summary["finding_count"] == 5

    assert (
        summary["unclassified_finding_count"]
        == 0
    )

    assert len(summary["topics"]) == 1

    topic = summary["topics"][0]

    assert (
        topic["topic_id"]
        == "pronunciation_palatal_consonants"
    )

    assert topic["exercise_findings"] == 5

    assert topic["exercise_review_groups"] == 1

    assert set(topic["target_sounds"]) == {
        "/ʎ/",
        "/ʎː/",
    }
    
@pytest.mark.parametrize(
    "word,sound,expected_topic,expected_sound",
    [
        (
            "montagna",
            "ɲ",
            "pronunciation_palatal_consonants",
            "/ɲ/",
        ),
        (
            "bagno",
            "[ɲː]",
            "pronunciation_palatal_consonants",
            "/ɲː/",
        ),
        (
            "passeggiata",
            "ddʒ",
            "pronunciation_double_consonants",
            "/dʒː/",
        ),
    ],
)
def test_additional_sound_classification(
    service,
    word,
    sound,
    expected_topic,
    expected_sound,
):
    finding = PronunciationFinding(
        word_it=word,
        target_sound=sound,
        issue_tr="Telaffuz çalışılabilir.",
        practice_it=word,
        confidence=0.9,
    )

    assert service.classify_finding(
        finding
    ) == (
        expected_topic,
        expected_sound,
    )


@pytest.mark.parametrize(
    "exercise_type",
    [
        "shadowing",
        "oral_response",
    ],
)
def test_other_spoken_exercises_contribute_findings(
    service,
    exercise_type,
):
    attempt = create_attempt("montagna")

    review = create_review(attempt)

    review.result.pronunciation_findings = [
        PronunciationFinding(
            word_it="montagna",
            target_sound="ɲ",
            issue_tr="Damaksıl ünsüz çalışılabilir.",
            practice_it="in montagna",
            confidence=0.9,
        )
    ]

    attempt.task = SpokenExerciseTask(
        exercise_type=exercise_type,
        prompt_it="Parla in italiano.",
        instruction_tr="İtalyanca konuş.",
        reference_text_it=(
            "Vado in montagna."
            if exercise_type == "shadowing"
            else None
        ),
    )

    service.storage.list_attempts.return_value = [
        attempt
    ]

    service.reviews.get_review.return_value = (
        review
    )

    summary = service.get_summary()

    assert summary["finding_count"] == 1

    assert summary["practice_attempt_count"] == 0

    assert summary["unclassified_finding_count"] == 0

    assert summary["topics"][0]["topic_id"] == (
        "pronunciation_palatal_consonants"
    )