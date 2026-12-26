import time

from backend.services.conversation_analyzer import (
    ConversationAnalyzer,
)
from backend.services.session_storage import (
    session_storage,
)


def main():
    sessions = [
        session
        for session in session_storage.list_sessions()
        if session["status"] == "completed"
        and session.get("user_message_count", 0) > 0
    ]

    if not sessions:
        print("No completed conversations available.")
        return

    session = sessions[0]
    session_id = session["session_id"]

    print("=" * 70)
    print("CONVERSATION ANALYSIS TEST")
    print("=" * 70)

    print(f"Session ID: {session_id}")
    print(f"Duration: {session['duration_seconds']} seconds")
    print(f"Messages: {session.get('message_count')}")
    print(f"Student messages: {session.get('user_message_count')}")
    print(f"Tutor messages: {session.get('tutor_message_count')}")

    analyzer = ConversationAnalyzer()

    print(f"Analysis model: {analyzer.model}")
    print("\nAnalyzing conversation...\n")

    started_at = time.perf_counter()

    try:
        record = analyzer.analyze(session_id)

        elapsed = time.perf_counter() - started_at

        output_path = (
            session_storage.get_session_path(session_id)
            / "analysis_test.json"
        )

        session_storage.write_json(
            output_path,
            record.model_dump(mode="json"),
        )

        print("=" * 70)
        print("ANALYSIS RESULT")
        print("=" * 70)

        print(
            record.model_dump_json(indent=2)
        )

        print("\n" + "=" * 70)
        print("ANALYSIS STATISTICS")
        print("=" * 70)

        result = record.result

        print(f"Analysis time: {elapsed:.2f} seconds")
        print(f"Estimated CEFR: {result.assessment.estimated_level}")
        print(f"Confidence: {result.assessment.confidence}")
        print(f"Corrected messages: {len(result.corrected_messages)}")
        print(f"Mistakes: {len(result.mistakes)}")
        print(f"Correct usages: {len(result.correct_usages)}")
        print(f"Topic assessments: {len(result.topic_assessments)}")
        print(f"Vocabulary suggestions: {len(result.vocabulary_suggestions)}")
        print(f"Learning priorities: {len(result.learning_priorities)}")
        print(f"Next conversation goals: {len(result.next_conversation_goals)}")

        print("\nTOKEN USAGE")

        for key, value in record.usage.items():
            print(f"{key}: {value}")

        print(f"\nResult saved to: {output_path}")

    finally:
        analyzer.close()


if __name__ == "__main__":
    main()