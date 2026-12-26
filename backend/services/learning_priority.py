from datetime import datetime, timezone

from ..models.learning_priority import (
    LearningAction,
    LearningPlan,
    PracticeExample,
    PriorityItem,
    PriorityLevel,
)
from ..models.learning_trend import TrendDirection
from ..models.topic_mastery import MasteryStatus
from .cefr_progress import cefr_progress
from .error_memory import error_memory
from .learner_profile import learner_profile
from .learning_trend import learning_trend
from .topic_mastery import topic_mastery
from ..models.target_tracking import TargetStatus
from .target_tracking import target_tracking

class LearningPriorityService:
    MAX_PRIORITIES = 5

    MAX_CONVERSATION_TOPICS = 3

    MAX_EXAMPLES = 3

    RECENT_ERROR_WINDOW = 5

    REVIEW_ACCURACY = 85

    REVIEW_MIN_USES = 5

    PRIORITY_ORDER = {
        PriorityLevel.HIGH: 0,
        PriorityLevel.MEDIUM: 1,
        PriorityLevel.LOW: 2,
    }

    def get_recent_error_sessions(
        self,
        history,
        trend,
    ):
        if history is None or trend is None:
            return set()

        recent_sessions = {
            item.session_id
            for item in trend.observations[
                -self.RECENT_ERROR_WINDOW:
            ]
        }

        return {
            occurrence.session_id
            for occurrence in history.occurrences
            if occurrence.session_id in recent_sessions
        }

    def get_examples(
        self,
        history,
        recent_error_sessions,
    ):
        if history is None:
            return []

        examples = []

        seen = set()

        for occurrence in reversed(
            history.occurrences
        ):
            if (
                occurrence.session_id
                not in recent_error_sessions
            ):
                continue

            key = (
                occurrence.original,
                occurrence.corrected,
            )

            if key in seen:
                continue

            seen.add(key)

            examples.append(
                PracticeExample(
                    original=occurrence.original,
                    corrected=occurrence.corrected,
                    natural_alternative=(
                        occurrence.natural_alternative
                    ),
                    explanation_tr=(
                        occurrence.explanation_tr
                    ),
                    session_id=occurrence.session_id,
                )
            )

            if len(examples) >= self.MAX_EXAMPLES:
                break

        return examples

    def evaluate_topic(
        self,
        topic,
        history=None,
        trend=None,
    ):
        if topic.recent.incorrect_uses == 0:
            return None

        mastery = topic_mastery.evaluate_topic(topic)

        direction = (
            trend.direction
            if trend is not None
            else TrendDirection.INSUFFICIENT_EVIDENCE
        )

        recent_error_sessions = (
            self.get_recent_error_sessions(
                history,
                trend,
            )
        )

        recent_accuracy = topic.recent.accuracy

        reasons = []

        strong_recent_performance = (
            recent_accuracy is not None
            and recent_accuracy >= self.REVIEW_ACCURACY
            and topic.recent.confirmed_uses
            >= self.REVIEW_MIN_USES
        )

        if strong_recent_performance:
            action = LearningAction.REVIEW

            priority = PriorityLevel.LOW

            reasons.append(
                "Son doğrulanmış kullanımlarında "
                "yüksek doğruluk gözlemlendi. "
                "Hafif tekrar yeterli olabilir."
            )

        elif len(recent_error_sessions) >= 2:
            action = LearningAction.LESSON

            priority = PriorityLevel.HIGH

            reasons.append(
                "Bu konuda farklı yakın konuşmalarda "
                "tekrarlayan hatalar gözlemlendi."
            )

        elif direction == TrendDirection.DECLINING:
            action = LearningAction.PRACTICE

            priority = PriorityLevel.HIGH

            reasons.append(
                "Son konuşmalarındaki doğru kullanım "
                "oranında gerileme gözlemlendi."
            )

        elif mastery.status == MasteryStatus.NEEDS_PRACTICE:
            action = LearningAction.PRACTICE

            priority = PriorityLevel.HIGH

            reasons.append(
                "Doğrulanmış kullanım örnekleri "
                "daha fazla pratik gerektiğini gösteriyor."
            )

        else:
            action = LearningAction.PRACTICE

            priority = PriorityLevel.MEDIUM

            reasons.append(
                "Bu konuda yakın zamanda doğrulanmış "
                "hata gözlemlendi. Doğal sohbet "
                "içerisinde yeniden pratik yapılabilir."
            )

        if direction == TrendDirection.IMPROVING:
            reasons.append(
                "Son konuşmalarda gelişim göstergeleri var."
            )

        if topic.has_assessment_mismatches:
            reasons.append(
                "Bu konudaki değerlendirme yalnızca "
                "doğrulanmış kullanım örneklerine dayanıyor."
            )

        if topic.lifetime.self_corrections:
            reasons.append(
                "Bazı hatalarını kendin düzeltebildin."
            )

        return PriorityItem(
            topic_id=topic.topic_id,
            topic_name=topic.topic_name,
            priority=priority,
            action=action,
            mastery_status=mastery.status,
            trend=direction,
            lifetime_errors=(
                topic.lifetime.incorrect_uses
            ),
            recent_errors=(
                topic.recent.incorrect_uses
            ),
            error_sessions=topic.error_sessions,
            recent_error_sessions=len(
                recent_error_sessions
            ),
            recent_accuracy=recent_accuracy,
            assessment_mismatch=(
                topic.has_assessment_mismatches
            ),
            reasons_tr=reasons,
            examples=self.get_examples(
                history,
                recent_error_sessions,
            ),
        )

    def sort_priorities(self, priorities):
        return sorted(
            priorities,
            key=lambda item: (
                self.PRIORITY_ORDER[item.priority],
                -item.recent_error_sessions,
                -item.recent_errors,
                item.recent_accuracy
                if item.recent_accuracy is not None
                else 101,
                item.topic_id,
            ),
        )
        
    def select_conversation_topics(
        self,
        priorities,
        target_history=None,
    ):
        priorities = self.sort_priorities(
            priorities
        )

        if not priorities:
            return []

        if (
            target_history is None
            or not target_history.sessions
        ):
            return [
                item.topic_id
                for item in priorities[
                    :self.MAX_CONVERSATION_TOPICS
                ]
            ]

        sessions = target_history.sessions

        last_selected = {}

        for index, session in enumerate(sessions):
            for target in session.targets:
                last_selected[target.topic_id] = (
                    index
                )

        latest_targets = {
            target.topic_id: target
            for target in sessions[-1].targets
        }

        consecutive_targets = set()

        if len(sessions) >= 2:
            previous_targets = {
                target.topic_id
                for target in sessions[-2].targets
            }

            consecutive_targets = (
                set(latest_targets)
                & previous_targets
            )

        selected = []

        retry_selected = False

        for priority_level in (
            PriorityLevel.HIGH,
            PriorityLevel.MEDIUM,
            PriorityLevel.LOW,
        ):
            candidates = [
                item
                for item in priorities
                if item.priority == priority_level
            ]

            if not retry_selected:
                for item in candidates:
                    previous = latest_targets.get(
                        item.topic_id
                    )

                    if previous is None:
                        continue

                    if item.topic_id in consecutive_targets:
                        continue

                    if item.action == LearningAction.REVIEW:
                        continue

                    if previous.status not in (
                        TargetStatus.NOT_OBSERVED,
                        TargetStatus.UNCONFIRMED,
                    ):
                        continue

                    selected.append(
                        item.topic_id
                    )

                    retry_selected = True

                    break

            if (
                len(selected)
                >= self.MAX_CONVERSATION_TOPICS
            ):
                return selected

            candidates = sorted(
                candidates,
                key=lambda item: last_selected.get(
                    item.topic_id,
                    -1,
                ),
            )

            for item in candidates:
                if item.topic_id in selected:
                    continue

                selected.append(
                    item.topic_id
                )

                if (
                    len(selected)
                    >= self.MAX_CONVERSATION_TOPICS
                ):
                    return selected

        return selected

    def select_plan_priorities(
        self,
        priorities,
        conversation_topics,
    ):
        priorities = self.sort_priorities(
            priorities
        )

        selected_ids = set(
            conversation_topics
        )

        included_ids = set(selected_ids)

        for item in priorities:
            if (
                len(included_ids)
                >= self.MAX_PRIORITIES
            ):
                break

            included_ids.add(
                item.topic_id
            )

        return [
            item
            for item in priorities
            if item.topic_id in included_ids
        ]

    def build_plan(
        self,
        profile=None,
        memory=None,
        trends=None,
        cefr=None,
        target_history=None,
    ):
        use_saved_history = profile is None

        if profile is None:
            profile = learner_profile.build_profile()

        if memory is None:
            memory = error_memory.build_memory(profile)

        if trends is None:
            trends = learning_trend.build_report(profile)

        if cefr is None:
            cefr = cefr_progress.build_report(profile)

        history_warnings = []

        if (
            target_history is None
            and use_saved_history
        ):
            try:
                target_history = (
                    target_tracking.build_history()
                )

            except (OSError, ValueError):
                history_warnings.append(
                    "Conversation target history unavailable"
                )

        if target_history is not None:
            history_warnings.extend(
                target_history.warnings
            )

        priorities = []

        for topic in profile.topics:
            item = self.evaluate_topic(
                topic,
                history=memory.get_topic(
                    topic.topic_id
                ),
                trend=trends.get_topic(
                    topic.topic_id
                ),
            )

            if item is not None:
                priorities.append(item)

        priorities = self.sort_priorities(
            priorities
        )

        conversation_topics = (
            self.select_conversation_topics(
                priorities,
                target_history=target_history,
            )
        )

        priorities = self.select_plan_priorities(
            priorities,
            conversation_topics,
        )

        learner_level = (
            cefr.overall.estimated_level
            or cefr.overall.provisional_level
        )
        
        conversation_level = (
            cefr_progress.get_conversation_level(
                cefr.overall
            )
        )

        level_is_provisional = (
            cefr.overall.estimated_level is None
            and cefr.overall.provisional_level is not None
        )

        lesson_topics = [
            item.topic_id
            for item in priorities
            if item.action == LearningAction.LESSON
        ]

        warnings = list(dict.fromkeys(
            profile.warnings
            + memory.warnings
            + trends.warnings
            + cefr.warnings
            + history_warnings
        ))

        return LearningPlan(
            generated_at=datetime.now(
                timezone.utc
            ).isoformat(),
            learner_level=learner_level,
            conversation_level=conversation_level,
            level_is_provisional=(
                level_is_provisional
            ),
            priorities=priorities,
            conversation_topic_ids=(
                conversation_topics
            ),
            lesson_topic_ids=lesson_topics,
            warnings=warnings,
        )

    def get_summary(self, plan=None):
        if plan is None:
            plan = self.build_plan()

        return {
            "learner_level": plan.learner_level,
            "conversation_level": (
                plan.conversation_level
            ),
            "level_is_provisional": (
                plan.level_is_provisional
            ),
            "priority_count": len(
                plan.priorities
            ),
            "conversation_topic_ids": (
                plan.conversation_topic_ids
            ),
            "lesson_topic_ids": (
                plan.lesson_topic_ids
            ),
            "priorities": [
                item.model_dump(mode="json")
                for item in plan.priorities
            ],
            "warnings": plan.warnings,
        }


learning_priority = LearningPriorityService()