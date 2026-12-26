import pytest

from backend.services.transcript_manager import TranscriptManager


def test_initial_transcript():
    manager = TranscriptManager()

    assert manager.get_messages() == []
    assert manager.get_full_transcript() == ""


def test_add_fragment():
    manager = TranscriptManager()

    manager.add_fragment(
        "user",
        "Ciao!",
        1.5,
    )

    messages = manager.get_messages()

    assert len(messages) == 1
    assert messages[0]["speaker"] == "user"
    assert messages[0]["text"] == "Ciao!"
    assert messages[0]["start_seconds"] == 1.5
    assert messages[0]["end_seconds"] == 1.5
    assert messages[0]["status"] == "in_progress"


def test_merge_fragments():
    manager = TranscriptManager()

    manager.add_fragment("user", "Ieri ho ", 1.0)
    manager.add_fragment("user", "andato al ", 2.0)
    manager.add_fragment("user", "supermercato.", 3.0)

    messages = manager.get_messages()

    assert len(messages) == 1

    assert messages[0]["text"] == (
        "Ieri ho andato al supermercato."
    )

    assert messages[0]["start_seconds"] == 1.0
    assert messages[0]["end_seconds"] == 3.0


def test_preserve_grammar_errors():
    manager = TranscriptManager()

    original = (
        "Ieri ho andato al supermercato "
        "perché avevo bisogno comprare qualcosa."
    )

    manager.add_fragment("user", original, 1.0)
    manager.finish_turn()

    assert manager.get_messages()[0]["text"] == original


def test_separate_speakers():
    manager = TranscriptManager()

    manager.add_fragment("user", "Ciao!", 1.0)
    manager.add_fragment("assistant", "Come stai?", 2.0)

    messages = manager.get_messages()

    assert len(messages) == 2
    assert messages[0]["speaker"] == "user"
    assert messages[1]["speaker"] == "assistant"


def test_finish_turn():
    manager = TranscriptManager()

    manager.add_fragment("user", "Ciao!", 1.0)
    manager.add_fragment("assistant", "Ciao!", 2.0)

    manager.finish_turn()

    messages = manager.get_messages()

    assert messages[0]["status"] == "completed"
    assert messages[1]["status"] == "completed"

    assert manager.current_messages["user"] is None
    assert manager.current_messages["assistant"] is None


def test_new_message_after_turn():
    manager = TranscriptManager()

    manager.add_fragment("user", "Ciao!", 1.0)
    manager.finish_turn()

    manager.add_fragment("user", "Sto bene.", 5.0)

    messages = manager.get_messages()

    assert len(messages) == 2
    assert messages[0]["sequence"] == 1
    assert messages[1]["sequence"] == 2

    assert messages[0]["message_id"] != messages[1]["message_id"]


def test_interrupt_tutor():
    manager = TranscriptManager()

    manager.add_fragment(
        "assistant",
        "Secondo me questa situazione",
        1.0,
    )

    manager.interrupt()

    messages = manager.get_messages()

    assert messages[0]["status"] == "interrupted"
    assert manager.current_messages["assistant"] is None


def test_incomplete_session():
    manager = TranscriptManager()

    manager.add_fragment("user", "Vorrei dire", 1.0)

    manager.finish_session()

    messages = manager.get_messages()

    assert messages[0]["status"] == "incomplete"
    assert manager.current_messages["user"] is None


def test_filter_messages():
    manager = TranscriptManager()

    manager.add_fragment("user", "Ciao!", 1.0)
    manager.add_fragment("assistant", "Come stai?", 2.0)

    manager.finish_turn()

    manager.add_fragment("user", "Sto bene.", 3.0)

    assert len(manager.get_user_messages()) == 2
    assert len(manager.get_tutor_messages()) == 1


def test_full_transcript():
    manager = TranscriptManager()

    manager.add_fragment("user", "Ciao!", 1.0)
    manager.add_fragment("assistant", "Come stai?", 2.0)

    manager.finish_turn()

    assert manager.get_full_transcript() == (
        "Studente: Ciao!\n\n"
        "Tutor: Come stai?"
    )


def test_empty_fragment():
    manager = TranscriptManager()

    result = manager.add_fragment("user", "", 1.0)

    assert result is None
    assert manager.get_messages() == []


def test_invalid_speaker():
    manager = TranscriptManager()

    with pytest.raises(ValueError):
        manager.add_fragment(
            "unknown",
            "Ciao",
            1.0,
        )


def test_message_copy():
    manager = TranscriptManager()

    manager.add_fragment("user", "Ciao!", 1.0)

    messages = manager.get_messages()
    messages[0]["text"] = "Modified"

    assert manager.get_messages()[0]["text"] == "Ciao!"