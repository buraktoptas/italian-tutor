import argparse
import wave

from pathlib import Path
from tempfile import TemporaryDirectory

from backend.models.spoken_exercise import (
    SpokenExerciseTask,
)
from backend.services.spoken_exercise_storage import (
    spoken_exercise_storage,
)
from backend.services.spoken_review_service import (
    spoken_review_service,
)


SAMPLE_RATE = 16000


TASKS = {
    "pronunciation": {
        "prompt_it": "Ripeti la parola.",
        "instruction_tr": "Kelimeyi tekrar et.",
        "reference_text_it": "sbagliare",
        "seconds": 6,
    },
    "shadowing": {
        "prompt_it": "Ascolta e ripeti.",
        "instruction_tr": "Cümleyi tekrar et.",
        "reference_text_it": (
            "Non avere paura di sbagliare."
        ),
        "seconds": 10,
    },
    "oral_response": {
        "prompt_it": (
            "Cosa fai nel tempo libero?"
        ),
        "instruction_tr": (
            "Soruyu doğal şekilde İtalyanca cevapla."
        ),
        "reference_text_it": None,
        "seconds": 20,
    },
}


def record_audio(
    path,
    seconds,
):
    import sounddevice as sd

    print(
        f"Recording for {seconds} seconds...",
        flush=True,
    )

    with sd.RawInputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="int16",
    ) as stream:
        data, overflow = stream.read(
            SAMPLE_RATE * seconds
        )

    if overflow:
        raise RuntimeError(
            "Microphone recording overflow"
        )

    with wave.open(
        str(path),
        "wb",
    ) as audio:
        audio.setnchannels(1)

        audio.setsampwidth(2)

        audio.setframerate(SAMPLE_RATE)

        audio.writeframes(
            bytes(data)
        )

    print("Recording completed.")


def create_attempt(
    exercise_type,
    audio_path,
):
    config = TASKS[exercise_type]

    task = SpokenExerciseTask(
        exercise_type=exercise_type,
        prompt_it=config["prompt_it"],
        instruction_tr=config["instruction_tr"],
        reference_text_it=(
            config["reference_text_it"]
        ),
    )

    print()
    print("=" * 60)
    print("SPOKEN EXERCISE")
    print("=" * 60)

    print(
        "Exercise type:",
        exercise_type,
    )

    print(task.instruction_tr)

    print(task.prompt_it)

    if task.reference_text_it:
        print(
            "Reference:",
            task.reference_text_it,
        )

    if audio_path is not None:
        return spoken_exercise_storage.create_attempt(
            task,
            audio_path,
        )

    input(
        "\nPress Enter to start recording..."
    )

    with TemporaryDirectory() as directory:
        path = (
            Path(directory)
            / "answer.wav"
        )

        record_audio(
            path,
            config["seconds"],
        )

        return spoken_exercise_storage.create_attempt(
            task,
            path,
        )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--type",
        choices=list(TASKS),
        default="pronunciation",
    )

    parser.add_argument(
        "--attempt-id",
        default=None,
    )

    parser.add_argument(
        "--audio",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--local-only",
        action="store_true",
    )

    args = parser.parse_args()

    if args.attempt_id:
        attempt = (
            spoken_exercise_storage.get_attempt(
                args.attempt_id
            )
        )

    else:
        attempt = create_attempt(
            args.type,
            args.audio,
        )

    print()
    print("=" * 60)
    print("SAVED RECORDING")
    print("=" * 60)

    print(
        attempt.model_dump_json(
            indent=2
        )
    )

    if args.local_only:
        print(
            "\nLocal-only test completed."
        )

        return

    existing = spoken_review_service.get_review(
        attempt.attempt_id
    )

    if existing is not None:
        print(
            "\nUsing cached review..."
        )

    else:
        print(
            "\nStarting AI review...",
            flush=True,
        )

    review = (
        spoken_review_service.review_attempt(
            attempt.attempt_id
        )
    )

    print()
    print("=" * 60)
    print("SPOKEN REVIEW")
    print("=" * 60)

    print(
        review.model_dump_json(
            indent=2
        )
    )


if __name__ == "__main__":
    main()