import argparse
import json

from pathlib import Path
from tempfile import TemporaryDirectory

from check_spoken_review import record_audio

from backend.models.spoken_exercise import (
    SpokenExerciseTask,
)
from backend.services.spoken_exercise_storage import (
    spoken_exercise_storage,
)
from backend.services.spoken_batch_service import (
    spoken_batch_service,
)


WORDS = [
    "sbagliare",
    "famiglia",
    "aglio",
    "scegliere",
    "figlio",
]


def record_word(
    word,
    index,
    total,
):
    print()
    print("=" * 60)
    print(f"WORD {index}/{total}")
    print("=" * 60)

    print(
        f"Reference: {word}",
        flush=True,
    )

    input(
        "\nPress Enter to start recording..."
    )

    task = SpokenExerciseTask(
        exercise_type="pronunciation",
        prompt_it="Ripeti la parola.",
        instruction_tr="Kelimeyi tekrar et.",
        reference_text_it=word,
    )

    with TemporaryDirectory() as directory:
        path = (
            Path(directory)
            / "answer.wav"
        )

        record_audio(
            path,
            seconds=6,
        )

        attempt = (
            spoken_exercise_storage.create_attempt(
                task,
                path,
            )
        )

    print(
        "Attempt ID:",
        attempt.attempt_id,
    )

    print(
        "Speech detected:",
        round(
            attempt.recording.detected_speech_seconds,
            2,
        ),
        "seconds",
    )

    return attempt.attempt_id


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--attempt-ids",
        nargs="+",
        default=None,
    )

    parser.add_argument(
        "--local-only",
        action="store_true",
    )

    args = parser.parse_args()

    if args.attempt_ids:
        attempt_ids = args.attempt_ids

    else:
        attempt_ids = []

        for index, word in enumerate(
            WORDS,
            start=1,
        ):
            attempt_id = record_word(
                word,
                index,
                len(WORDS),
            )

            attempt_ids.append(
                attempt_id
            )

    print()
    print("=" * 60)
    print("SAVED ATTEMPTS")
    print("=" * 60)

    for attempt_id in attempt_ids:
        attempt = (
            spoken_exercise_storage.get_attempt(
                attempt_id
            )
        )

        print(
            attempt.task.reference_text_it,
            "|",
            attempt_id,
        )

    print()
    print("Review command:")
    print(
        "python -u check_spoken_batch.py "
        "--attempt-ids "
        + " ".join(attempt_ids)
    )

    if args.local_only:
        print(
            "\nLocal-only test completed."
        )

        return

    print()
    print(
        "Starting batch review...",
        flush=True,
    )

    result = (
        spoken_batch_service.review_attempts(
            attempt_ids
        )
    )

    print()
    print("=" * 60)
    print("BATCH REVIEW")
    print("=" * 60)

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        )
    )

    print()
    print("=" * 60)
    print("PRONUNCIATION SUMMARY")
    print("=" * 60)

    scores = []

    for review in result["reviews"]:
        attempt = (
            spoken_exercise_storage.get_attempt(
                review["attempt_id"]
            )
        )

        assessment = review["result"]

        score = assessment[
            "pronunciation_score"
        ]

        if score is not None:
            scores.append(score)

        print(
            attempt.task.reference_text_it,
            "| Score:", score,
            "| Confidence:",
            assessment["confidence"],
            "| Status:",
            assessment["status"],
        )

    if scores:
        print(
            "\nAverage pronunciation score:",
            round(
                sum(scores) / len(scores),
                2,
            ),
        )

    print(
        "Cached reviews:",
        result["cached_count"],
    )

    print(
        "New reviews:",
        result["new_review_count"],
    )

    print(
        "Total tokens:",
        result["usage"].get(
            "total_token_count",
            0,
        ),
    )


if __name__ == "__main__":
    main()