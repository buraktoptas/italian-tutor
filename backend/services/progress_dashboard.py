from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .cefr_progress import cefr_progress
from .error_memory import error_memory
from .exercise_service import exercise_service
from .learner_profile import learner_profile
from .learning_topic_registry import learning_topic_registry
from .learning_trend import learning_trend
from .lesson_service import lesson_service
from .pronunciation_memory import pronunciation_memory
from .session_storage import session_storage
from .spoken_exercise_storage import spoken_exercise_storage
from .spoken_review_service import spoken_review_service
from .topic_mastery import topic_mastery
from .vocabulary_review import vocabulary_review


class ProgressDashboardService:
    PERIODS = (7, 30, 90)

    CONVERSATION_GOAL_SECONDS = 900

    MIN_REVIEW_CONFIDENCE = 0.75

    MAX_SPOKEN_OBSERVATIONS = 20

    ACTIVITY_FIELDS = (
        "conversation_sessions",
        "conversation_seconds",
        "vocabulary_reviews",
        "written_attempts",
        "pronunciation_attempts",
        "shadowing_attempts",
        "oral_response_attempts",
    )

    def __init__(
        self,
        clock=None,
        timezone_name="Europe/Rome",
    ):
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

    def empty_activity(self):
        return {
            field: 0
            for field in self.ACTIVITY_FIELDS
        }

    def get_vocabulary_states(self, memory):
        states = []

        for card in memory.cards:
            state = vocabulary_review.get_state(
                card.card_id
            )

            if state is not None:
                states.append(state)

        return states

    def get_written_attempts(self):
        attempts = []

        for topic in learning_topic_registry.list_topics():
            lessons = (
                lesson_service.storage.list_lessons(
                    topic.topic_id
                )
            )

            for lesson in lessons:
                attempts.extend(
                    exercise_service.get_attempts(
                        topic.topic_id,
                        lesson.lesson_id,
                    )
                )

        return attempts

    def build_activity(
        self,
        today,
        sessions,
        spoken_attempts,
        vocabulary_states,
        written_attempts,
    ):
        activity = defaultdict(
            self.empty_activity
        )

        warnings = []

        def get_activity_day(value):
            if value is None:
                return None

            try:
                day = self.get_date(value)

            except (TypeError, ValueError, AttributeError):
                warnings.append(
                    f"Invalid activity date: {value}"
                )

                return None

            if day > today:
                return None

            return day

        for session in sessions:
            if session.get("status") == "in_progress":
                continue

            day = get_activity_day(
                session.get("ended_at")
            )

            duration = (
                session.get("duration_seconds") or 0
            )

            if day is None or duration <= 0:
                continue

            activity[day]["conversation_sessions"] += 1

            activity[day]["conversation_seconds"] += (
                duration
            )

        spoken_fields = {
            "pronunciation": "pronunciation_attempts",
            "shadowing": "shadowing_attempts",
            "oral_response": "oral_response_attempts",
        }

        for attempt in spoken_attempts:
            day = get_activity_day(
                attempt.created_at
            )

            field = spoken_fields.get(
                attempt.task.exercise_type
            )

            if day is None or field is None:
                continue

            activity[day][field] += 1

        for state in vocabulary_states:
            for review in state.reviews:
                day = get_activity_day(
                    review.reviewed_at
                )

                if day is not None:
                    activity[day]["vocabulary_reviews"] += 1

        for attempt in written_attempts:
            day = get_activity_day(
                attempt.submitted_at
            )

            if day is not None:
                activity[day]["written_attempts"] += 1

        return {
            "days": dict(activity),
            "warnings": list(
                dict.fromkeys(warnings)
            ),
        }

    def get_totals(self, days):
        totals = {
            field: sum(
                day[field]
                for day in days
            )
            for field in self.ACTIVITY_FIELDS
        }

        totals["conversation_seconds"] = round(
            totals["conversation_seconds"],
            3,
        )

        return totals

    def is_active_day(self, activity):
        return any(
            activity[field] > 0
            for field in self.ACTIVITY_FIELDS
        )

    def build_period(self, activity, today, days):
        start = today - timedelta(
            days=days - 1
        )

        timeline = []

        for offset in range(days):
            date = start + timedelta(
                days=offset
            )

            values = activity.get(
                date,
                self.empty_activity(),
            )

            timeline.append(
                {
                    "date": date.isoformat(),
                    **values,
                    "active": self.is_active_day(
                        values
                    ),
                    "conversation_goal_completed": (
                        values["conversation_seconds"]
                        >= self.CONVERSATION_GOAL_SECONDS
                    ),
                }
            )

        totals = self.get_totals(timeline)

        active_days = sum(
            day["active"]
            for day in timeline
        )

        goal_days = sum(
            day["conversation_goal_completed"]
            for day in timeline
        )

        return {
            "days": days,
            "start_date": start.isoformat(),
            "end_date": today.isoformat(),
            "active_days": active_days,
            "conversation_goal_days": goal_days,

            "activity_rate": round(
                active_days / days * 100,
                2,
            ),

            "conversation_goal_rate": round(
                goal_days / days * 100,
                2,
            ),

            "average_daily_conversation_seconds": round(
                totals["conversation_seconds"]
                / days,
                2,
            ),

            "totals": totals,

            "timeline": timeline,
        }

    def calculate_streaks(self, activity, today):
        active_dates = {
            day
            for day, values in activity.items()
            if (
                day <= today
                and self.is_active_day(values)
            )
        }

        current = 0

        day = today

        if day not in active_dates:
            day -= timedelta(days=1)

        while day in active_dates:
            current += 1

            day -= timedelta(days=1)

        longest = 0

        running = 0

        previous = None

        for day in sorted(active_dates):
            if (
                previous is not None
                and day == previous + timedelta(days=1)
            ):
                running += 1

            else:
                running = 1

            longest = max(
                longest,
                running,
            )

            previous = day

        return {
            "current_streak_days": current,
            "longest_streak_days": longest,
            "total_active_days": len(active_dates),
            "active_today": today in active_dates,
        }

    def build_topic_details(
        self,
        profile,
        trends,
        errors,
    ):
        evaluations = (
            topic_mastery.evaluate_profile(
                profile
            )
        )

        trends_by_topic = {
            topic.topic_id: topic
            for topic in trends.topics
        }

        registry_topics = {
            topic.topic_id: topic
            for topic in learning_topic_registry.list_topics()
        }

        results = []

        for evaluation in evaluations:
            topic_id = evaluation.topic_id

            topic = registry_topics.get(
                topic_id
            )

            trend = trends_by_topic.get(
                topic_id
            )

            history = errors.get_topic(
                topic_id
            )

            examples = []

            if history is not None:
                occurrences = sorted(
                    history.occurrences,
                    key=lambda item: (
                        item.observed_at,
                        item.attempt_id,
                    ),
                    reverse=True,
                )

                seen = set()

                for occurrence in occurrences:
                    key = (
                        occurrence.original,
                        occurrence.corrected,
                    )

                    if key in seen:
                        continue

                    seen.add(key)

                    examples.append(
                        {
                            "original": occurrence.original,
                            "corrected": occurrence.corrected,
                            "natural_alternative": (
                                occurrence.natural_alternative
                            ),
                            "explanation_tr": (
                                occurrence.explanation_tr
                            ),
                            "observed_at": (
                                occurrence.observed_at
                            ),
                        }
                    )

                    if len(examples) >= 3:
                        break

            results.append(
                {
                    **evaluation.model_dump(
                        mode="json"
                    ),

                    "group": (
                        topic.group.value
                        if topic is not None
                        else None
                    ),

                    "introduced_level": (
                        topic.introduced_level.value
                        if topic is not None
                        else None
                    ),

                    "topic_name_tr": (
                        topic.name_tr
                        if topic is not None
                        else None
                    ),

                    "trend": (
                        trend.model_dump(mode="json")
                        if trend is not None
                        else None
                    ),

                    "error_examples": examples,
                }
            )

        return results

    def build_pronunciation_history(self, memory):
        by_word = defaultdict(list)

        for attempt in memory.practice_attempts:
            if (
                attempt.status != "assessed"
                or attempt.score is None
                or not attempt.reference_text_it
            ):
                continue

            key = (
                attempt.reference_text_it
                .strip()
                .casefold()
            )

            by_word[key].append(attempt)

        words = []

        for attempts in by_word.values():
            attempts.sort(
                key=lambda item: (
                    self.get_date(item.observed_at),
                    datetime.fromisoformat(
                        item.observed_at
                    ),
                    item.attempt_id,
                )
            )

            first = attempts[0]
            latest = attempts[-1]

            scores = [
                {
                    "attempt_id": attempt.attempt_id,
                    "observed_at": attempt.observed_at,
                    "score": attempt.score,
                    "confidence": attempt.confidence,
                }
                for attempt in attempts
            ]

            words.append(
                {
                    "word": latest.reference_text_it,

                    "attempt_count": len(attempts),

                    "first_score": first.score,

                    "latest_score": latest.score,

                    "score_change": (
                        round(
                            latest.score - first.score,
                            2,
                        )
                        if len(attempts) >= 2
                        else None
                    ),

                    "observations": scores,
                }
            )

        return sorted(
            words,
            key=lambda item: (
                -item["attempt_count"],
                item["word"].casefold(),
            ),
        )

    def build_spoken_history(self, attempts):
        modes = {
            "shadowing": [],
            "oral_response": [],
        }

        warnings = []

        for attempt in attempts:
            exercise_type = (
                attempt.task.exercise_type
            )

            if exercise_type not in modes:
                continue

            try:
                review = spoken_review_service.get_review(
                    attempt.attempt_id
                )

            except (OSError, ValueError):
                warnings.append(
                    f"Spoken review unavailable: "
                    f"{attempt.attempt_id}"
                )

                continue

            if review is None:
                continue

            if review.attempt_id != attempt.attempt_id:
                warnings.append(
                    f"Spoken review mismatch: "
                    f"{attempt.attempt_id}"
                )

                continue

            result = review.result

            if (
                result.status != "assessed"
                or result.confidence
                < self.MIN_REVIEW_CONFIDENCE
            ):
                continue

            modes[exercise_type].append(
                {
                    "attempt_id": attempt.attempt_id,

                    "created_at": attempt.created_at,

                    "task": (
                        attempt.task.reference_text_it
                        or attempt.task.prompt_it
                    ),

                    "duration_seconds": (
                        attempt.recording.duration_seconds
                    ),

                    "pronunciation_score": (
                        result.pronunciation_score
                    ),

                    "rhythm_score": result.rhythm_score,

                    "fluency_score": result.fluency_score,

                    "grammar_score": result.grammar_score,

                    "vocabulary_score": result.vocabulary_score,

                    "confidence": result.confidence,

                    "model": review.model,
                }
            )

        for exercise_type, observations in modes.items():
            observations.sort(
                key=lambda item: (
                    datetime.fromisoformat(
                        item["created_at"]
                    ),
                    item["attempt_id"],
                )
            )

            modes[exercise_type] = observations[
                -self.MAX_SPOKEN_OBSERVATIONS:
            ]

        return {
            **modes,
            "warnings": warnings,
        }

    def build_dashboard(self):
        now = self.clock()

        today = self.get_date(now)

        profile = learner_profile.build_profile()

        cefr = cefr_progress.build_report(
            profile
        )

        trends = learning_trend.build_report(
            profile
        )

        errors = error_memory.build_memory(
            profile
        )

        pronunciation = (
            pronunciation_memory.build_memory()
        )

        vocabulary = (
            vocabulary_review.memory.build_memory()
        )

        vocabulary_states = (
            self.get_vocabulary_states(vocabulary)
        )

        sessions = session_storage.list_sessions()

        spoken_attempts = (
            spoken_exercise_storage.list_attempts()
        )

        written_attempts = (
            self.get_written_attempts()
        )

        activity_result = self.build_activity(
            today=today,
            sessions=sessions,
            spoken_attempts=spoken_attempts,
            vocabulary_states=vocabulary_states,
            written_attempts=written_attempts,
        )

        activity = activity_result["days"]

        pronunciation_summary = (
            pronunciation_memory.get_summary(
                pronunciation
            )
        )

        vocabulary_summary = (
            vocabulary_review.get_summary(
                memory=vocabulary
            )
        )

        spoken_history = (
            self.build_spoken_history(
                spoken_attempts
            )
        )

        periods = {
            str(days): self.build_period(
                activity,
                today,
                days,
            )
            for days in self.PERIODS
        }

        warnings = (
            list(profile.warnings)
            + list(cefr.warnings)
            + list(trends.warnings)
            + list(errors.warnings)
            + list(pronunciation_summary["warnings"])
            + list(vocabulary_summary["warnings"])
            + list(activity_result["warnings"])
            + list(spoken_history["warnings"])
        )

        return {
            "version": "1.0",

            "generated_at": now.isoformat(),

            "date": today.isoformat(),

            "timezone": self.timezone.key,

            "overview": {
                **self.get_totals(
                    list(activity.values())
                ),

                "analyzed_sessions": (
                    profile.analyzed_sessions
                ),

                "analyzed_conversation_seconds": (
                    profile.conversation_seconds
                ),

                "observed_topics": (
                    profile.observed_topic_count
                ),

                "recurring_error_topics": (
                    profile.recurring_error_topic_count
                ),

                "total_correct_uses": (
                    profile.total_correct_uses
                ),

                "total_incorrect_uses": (
                    profile.total_incorrect_uses
                ),

                "self_corrections": (
                    profile.total_self_corrections
                ),

                "assisted_corrections": (
                    profile.total_assisted_corrections
                ),

                "conversation_level": (
                    cefr_progress.get_conversation_level(
                        cefr.overall
                    )
                ),
            },

            "activity": {
                "streaks": self.calculate_streaks(
                    activity,
                    today,
                ),

                "periods": periods,
            },

            "cefr": cefr.model_dump(
                mode="json"
            ),

            "mastery": (
                topic_mastery.get_summary(profile)
            ),

            "trends": (
                learning_trend.get_summary(trends)
            ),

            "topics": self.build_topic_details(
                profile,
                trends,
                errors,
            ),

            "pronunciation": {
                **pronunciation_summary,

                "word_history": (
                    self.build_pronunciation_history(
                        pronunciation
                    )
                ),
            },

            "vocabulary": vocabulary_summary,

            "spoken": spoken_history,

            "warnings": list(
                dict.fromkeys(warnings)
            ),
        }


progress_dashboard = ProgressDashboardService()