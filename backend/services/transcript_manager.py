from uuid import uuid4


class TranscriptManager:
    def __init__(self):
        self.messages = []

        self.current_messages = {
            "user": None,
            "assistant": None,
        }

    def add_fragment(self, speaker, text, timestamp):
        if speaker not in self.current_messages:
            raise ValueError(
                f"Invalid speaker: {speaker}"
            )

        if not text:
            return None

        message = self.current_messages[speaker]

        if message is None:
            message = {
                "message_id": str(uuid4()),
                "sequence": len(self.messages) + 1,
                "speaker": speaker,
                "text": "",
                "start_seconds": round(timestamp, 3),
                "end_seconds": None,
                "status": "in_progress",
            }

            self.messages.append(message)
            self.current_messages[speaker] = message

        message["text"] += text

        message["end_seconds"] = round(
            timestamp,
            3,
        )

        return message

    def finish_message(
        self,
        speaker,
        status="completed",
    ):
        message = self.current_messages[speaker]

        if message is None:
            return None

        message["status"] = status
        self.current_messages[speaker] = None

        return message

    def finish_turn(self):
        self.finish_message("user")
        self.finish_message("assistant")

    def interrupt(self):
        self.finish_message(
            "assistant",
            status="interrupted",
        )

    def finish_session(self):
        for speaker in self.current_messages:
            self.finish_message(
                speaker,
                status="incomplete",
            )

    def get_messages(self):
        return [
            message.copy()
            for message in self.messages
        ]

    def get_user_messages(self):
        return [
            message.copy()
            for message in self.messages
            if message["speaker"] == "user"
        ]

    def get_tutor_messages(self):
        return [
            message.copy()
            for message in self.messages
            if message["speaker"] == "assistant"
        ]

    def get_full_transcript(self):
        lines = []

        for message in self.messages:
            speaker = (
                "Studente"
                if message["speaker"] == "user"
                else "Tutor"
            )

            lines.append(
                f"{speaker}: {message['text']}"
            )

        return "\n\n".join(lines)