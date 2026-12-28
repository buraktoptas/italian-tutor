from pathlib import Path
from uuid import UUID, uuid4

from ..models.lesson import LessonRecord
from .learning_topic_registry import (
    learning_topic_registry,
)


BASE_DIR = Path(__file__).resolve().parents[2]


class LessonStorage:
    def __init__(self, base_dir=None):
        self.base_dir = Path(
            base_dir
            if base_dir is not None
            else BASE_DIR / "data" / "lessons"
        )

    def get_topic_path(self, topic_id):
        learning_topic_registry.require_topic(
            topic_id
        )

        return self.base_dir / topic_id

    def get_lesson_path(self, topic_id, lesson_id):
        if str(UUID(lesson_id)) != lesson_id:
            raise ValueError(
                "Invalid lesson ID"
            )

        return (
            self.get_topic_path(topic_id)
            / f"{lesson_id}.json"
        )

    def save(self, record):
        path = self.get_lesson_path(
            record.context.topic_id,
            record.lesson_id,
        )

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        if path.exists():
            raise ValueError(
                "Lesson already exists"
            )

        temporary_path = path.with_suffix(
            f".{uuid4().hex}.tmp"
        )

        try:
            temporary_path.write_text(
                record.model_dump_json(indent=2),
                encoding="utf-8",
            )

            temporary_path.replace(path)

        finally:
            temporary_path.unlink(
                missing_ok=True
            )

        return record

    def get_lesson(self, topic_id, lesson_id):
        path = self.get_lesson_path(
            topic_id,
            lesson_id,
        )

        if not path.exists():
            return None

        record = LessonRecord.model_validate_json(
            path.read_text(
                encoding="utf-8"
            )
        )

        if (
            record.context.topic_id != topic_id
            or record.lesson_id != lesson_id
        ):
            raise ValueError(
                "Stored lesson identity mismatch"
            )

        return record

    def list_lessons(self, topic_id):
        topic_path = self.get_topic_path(
            topic_id
        )

        records = [
            self.get_lesson(
                topic_id,
                path.stem,
            )
            for path in topic_path.glob("*.json")
        ]

        return sorted(
            (
                record
                for record in records
                if record is not None
            ),
            key=lambda record: (
                record.created_at,
                record.lesson_id,
            ),
            reverse=True,
        )

    def get_latest(self, topic_id):
        records = self.list_lessons(
            topic_id
        )

        return records[0] if records else None

    def list_saved_topics(self):
        return sorted(
            path.name
            for path in self.base_dir.glob("*")
            if path.is_dir()
            and learning_topic_registry.exists(
                path.name
            )
            and any(path.glob("*.json"))
        )


lesson_storage = LessonStorage()