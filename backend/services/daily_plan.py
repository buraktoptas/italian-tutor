from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .exercise_service import exercise_service
from .learning_priority import learning_priority
from .lesson_service import lesson_service
from .pronunciation_memory import pronunciation_memory
from .session_storage import session_storage
from .spoken_exercise_storage import spoken_exercise_storage
from .vocabulary_review import vocabulary_review
from itertools import zip_longest

class DailyPlanService:
    CONVERSATION_GOAL_SECONDS = 15 * 60

    VOCABULARY_GOAL = 20
    NEW_VOCABULARY_GOAL = 10

    GRAMMAR_GOAL = 3

    PRONUNCIATION_GOAL = 5
    SHADOWING_GOAL = 1
    ORAL_RESPONSE_GOAL = 1

    def __init__(
        self,
        sessions=None,
        spoken=None,
        vocabulary=None,
        pronunciation=None,
        priorities=None,
        lessons=None,
        exercises=None,
        clock=None,
        timezone_name="Europe/Rome",
    ):
        self.sessions = sessions or session_storage
        self.spoken = spoken or spoken_exercise_storage
        self.vocabulary = vocabulary or vocabulary_review

        self.pronunciation = (
            pronunciation or pronunciation_memory
        )

        self.priorities = (
            priorities or learning_priority
        )

        self.lessons = lessons or lesson_service
        self.exercises = exercises or exercise_service

        self.clock = clock or (
            lambda: datetime.now(timezone.utc)
        )

        self.timezone = ZoneInfo(timezone_name)

    def get_date(self, value):
        if isinstance(value, str):
            value = datetime.fromisoformat(value)

        if value.utcoffset() is None:
            raise ValueError(
                "Datetime must include timezone"
            )

        return value.astimezone(
            self.timezone
        ).date()

    def is_today(self, value, today):
        return (
            value is not None
            and self.get_date(value) == today
        )

    def build_task(
        self,
        task_id,
        title,
        description,
        completed,
        target,
        unit,
        estimated_minutes,
        href,
        details=None,
    ):
        if target == 0:
            status = "not_needed"

        elif completed >= target:
            status = "completed"

        elif completed > 0:
            status = "in_progress"

        else:
            status = "pending"

        return {
            "task_id": task_id,
            "title": title,
            "description": description,
            "completed": completed,
            "target": target,
            "remaining": max(
                0,
                target - completed,
            ),
            "unit": unit,
            "status": status,
            "estimated_minutes": (
                estimated_minutes
                if target > 0
                else 0
            ),
            "href": href,
            "details": details or {},
        }

    def get_conversation_seconds(self, today):
        seconds = 0

        for session in self.sessions.list_sessions():
            if session["status"] == "in_progress":
                continue

            if not self.is_today(
                session.get("ended_at"),
                today,
            ):
                continue

            seconds += max(
                0,
                session.get("duration_seconds") or 0,
            )

        return round(seconds, 3)

    def build_conversation_task(
        self,
        today,
        plan,
    ):
        return self.build_task(
            task_id="conversation",
            title="Conversazione libera",
            description=(
                "Parla in italiano seguendo "
                "i tuoi obiettivi personalizzati."
            ),
            completed=self.get_conversation_seconds(
                today
            ),
            target=self.CONVERSATION_GOAL_SECONDS,
            unit="seconds",
            estimated_minutes=15,
            href="/",
            details={
                "conversation_topic_ids": (
                    plan.conversation_topic_ids
                ),
            },
        )

    def build_vocabulary_task(self, today):
        memory = self.vocabulary.memory.build_memory()

        summary = self.vocabulary.get_summary(
            memory=memory
        )

        reviews_today = 0

        new_cards_today = 0

        for card in memory.cards:
            state = self.vocabulary.get_state(
                card.card_id
            )

            if state is None:
                continue

            if (
                state.reviews
                and self.is_today(
                    state.reviews[0].reviewed_at,
                    today,
                )
            ):
                new_cards_today += 1

            reviews_today += sum(
                self.is_today(
                    review.reviewed_at,
                    today,
                )
                for review in state.reviews
            )

        remaining_new_limit = max(
            0,
            self.NEW_VOCABULARY_GOAL
            - new_cards_today,
        )

        available = (
            summary["due_cards"]
            + min(
                remaining_new_limit,
                summary["new_cards"],
            )
        )

        target = min(
            self.VOCABULARY_GOAL,
            reviews_today + available,
        )

        return self.build_task(
            task_id="vocabulary",
            title="Ripasso del vocabolario",
            description=(
                "Ripassa le parole disponibili "
                "e consolida quelle già studiate."
            ),
            completed=reviews_today,
            target=target,
            unit="reviews",
            estimated_minutes=3,
            href="/static/vocabulary.html",
            details={
                "due_cards": summary["due_cards"],
                "new_cards": summary["new_cards"],
                "available_cards": (
                    summary["available_cards"]
                ),
                "new_cards_today": new_cards_today,
                "warnings": summary["warnings"],
            },
        )

    def get_grammar_topic(self, plan):
        topic_ids = (
            plan.lesson_topic_ids
            or plan.conversation_topic_ids
        )

        for topic_id in topic_ids:
            priority = plan.get_topic(topic_id)

            if priority is not None:
                return priority

        return None

    def build_grammar_task(
        self,
        today,
        plan,
    ):
        priority = self.get_grammar_topic(plan)

        if priority is None:
            return self.build_task(
                task_id="grammar",
                title="Grammatica",
                description=(
                    "Nessun argomento prioritario "
                    "disponibile."
                ),
                completed=0,
                target=0,
                unit="exercises",
                estimated_minutes=5,
                href="/static/lessons.html",
            )

        topic_id = priority.topic_id

        lesson = self.lessons.get_lesson(
            topic_id
        )

        completed_indexes = set()

        target = self.GRAMMAR_GOAL

        if lesson is not None:
            target = min(
                target,
                len(lesson.content.exercises),
            )

            attempts = self.exercises.get_attempts(
                topic_id,
                lesson.lesson_id,
            )

            completed_indexes = {
                attempt.exercise_index
                for attempt in attempts
                if self.is_today(
                    attempt.submitted_at,
                    today,
                )
            }

        return self.build_task(
            task_id="grammar",
            title="Grammatica",
            description=priority.topic_name,
            completed=len(completed_indexes),
            target=target,
            unit="exercises",
            estimated_minutes=5,
            href="/static/lessons.html",
            details={
                "topic_id": topic_id,
                "topic_name": priority.topic_name,
                "lesson_available": lesson is not None,
                "lesson_id": (
                    lesson.lesson_id
                    if lesson is not None
                    else None
                ),
            },
        )

    def build_pronunciation_task(
        self,
        attempts,
        summary,
    ):
        practiced_words = {
            attempt.task.reference_text_it
            .strip()
            .casefold()

            for attempt in attempts

            if (
                attempt.task.exercise_type
                == "pronunciation"
                and attempt.task.reference_text_it
            )
        }

        topic_words = [
            topic["words"]
            for topic in summary["topics"]
        ]

        words = [
            word
            for group in zip_longest(*topic_words)
            for word in group
            if word is not None
        ]

        words = list(
            dict.fromkeys(words)
        )

        for word in [
            "famiglia",
            "notte",
            "montagna",
            "passeggiata",
            "ragazzo",
        ]:
            if word not in words:
                words.append(word)

        return self.build_task(
            task_id="pronunciation",
            title="Pronuncia",
            description=(
                "Allenati con le parole "
                "che richiedono più attenzione."
            ),
            completed=len(practiced_words),
            target=self.PRONUNCIATION_GOAL,
            unit="words",
            estimated_minutes=4,
            href="/static/pronunciation.html",
            details={
                "suggested_words": words[
                    :self.PRONUNCIATION_GOAL
                ],
                "practiced_words": sorted(
                    practiced_words
                ),
                "topics": summary["topics"],
            },
        )

    def build_shadowing_task(self, attempts):
        completed = sum(
            attempt.task.exercise_type == "shadowing"
            for attempt in attempts
        )

        return self.build_task(
            task_id="shadowing",
            title="Shadowing",
            description=(
                "Ascolta e ripeti una frase "
                "curando ritmo e intonazione."
            ),
            completed=completed,
            target=self.SHADOWING_GOAL,
            unit="recordings",
            estimated_minutes=3,
            href="/static/speaking.html",
        )

    def build_oral_response_task(self, attempts):
        completed = sum(
            attempt.task.exercise_type == "oral_response"
            for attempt in attempts
        )

        return self.build_task(
            task_id="oral_response",
            title="Risposta libera",
            description=(
                "Esprimiti spontaneamente "
                "rispondendo a una domanda."
            ),
            completed=completed,
            target=self.ORAL_RESPONSE_GOAL,
            unit="recordings",
            estimated_minutes=2,
            href="/static/speaking.html",
        )

    def build_plan(self):
        now = self.clock()

        today = self.get_date(now)

        priority_plan = (
            self.priorities.build_plan()
        )

        pronunciation_summary = (
            self.pronunciation.get_summary()
        )

        attempts_today = [
            attempt
            for attempt in self.spoken.list_attempts()
            if self.is_today(
                attempt.created_at,
                today,
            )
        ]

        tasks = [
            self.build_conversation_task(
                today,
                priority_plan,
            ),

            self.build_vocabulary_task(today),

            self.build_grammar_task(
                today,
                priority_plan,
            ),

            self.build_pronunciation_task(
                attempts_today,
                pronunciation_summary,
            ),

            self.build_shadowing_task(
                attempts_today
            ),

            self.build_oral_response_task(
                attempts_today
            ),
        ]

        active_tasks = [
            task
            for task in tasks
            if task["status"] != "not_needed"
        ]

        completed_tasks = [
            task
            for task in active_tasks
            if task["status"] == "completed"
        ]

        progress_percentage = (
            round(
                len(completed_tasks)
                / len(active_tasks)
                * 100,
                2,
            )
            if active_tasks
            else 100
        )

        warnings = list(
            priority_plan.warnings
        )

        warnings.extend(
            pronunciation_summary["warnings"]
        )

        warnings.extend(
            tasks[1]["details"]["warnings"]
        )

        return {
            "version": "1.0",
            "generated_at": now.isoformat(),
            "date": today.isoformat(),
            "timezone": self.timezone.key,

            "learner_level": (
                priority_plan.learner_level
            ),

            "conversation_level": (
                priority_plan.conversation_level
            ),

            "total_tasks": len(active_tasks),

            "completed_tasks": len(
                completed_tasks
            ),

            "progress_percentage": (
                progress_percentage
            ),

            "estimated_minutes": sum(
                task["estimated_minutes"]
                for task in active_tasks
            ),

            "remaining_estimated_minutes": sum(
                task["estimated_minutes"]
                for task in active_tasks
                if task["status"] != "completed"
            ),

            "tasks": tasks,

            "warnings": list(
                dict.fromkeys(warnings)
            ),
        }


daily_plan = DailyPlanService()