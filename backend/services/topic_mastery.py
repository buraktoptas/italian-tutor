from ..models.topic_mastery import (
    MasteryStatus,
    TopicMastery,
)


class TopicMasteryService:
    MIN_CONFIRMED_USES = 8

    MIN_CONFIRMED_SESSIONS = 3

    MIN_RECENT_CONFIRMED_USES = 5

    PRACTICE_THRESHOLD = 60

    STRONG_THRESHOLD = 85

    EXPLANATIONS = {
        MasteryStatus.NOT_OBSERVED: (
            "Bu konu henüz konuşmalarında gözlemlenmedi."
        ),
        MasteryStatus.UNCONFIRMED: (
            "Bu konuda gözlemler mevcut ancak güvenilir "
            "bir değerlendirme için doğrulanmış kullanım yok."
        ),
        MasteryStatus.INSUFFICIENT_EVIDENCE: (
            "Bu konudaki yeterliliğini değerlendirmek için "
            "daha fazla konuşma ve kullanım örneği gerekiyor."
        ),
        MasteryStatus.NEEDS_PRACTICE: (
            "Son kullanımların bu konu üzerinde daha fazla "
            "pratik yapmanın yararlı olacağını gösteriyor."
        ),
        MasteryStatus.DEVELOPING: (
            "Bu konuyu kullanabiliyorsun ancak daha istikrarlı "
            "ve doğal kullanım için pratik yapmaya devam etmelisin."
        ),
        MasteryStatus.STRONG: (
            "Gözlemlenen kullanımların bu konuda güçlü "
            "ve istikrarlı bir performans gösteriyor."
        ),
    }

    def has_sufficient_evidence(self, topic):
        return (
            topic.lifetime.confirmed_uses
            >= self.MIN_CONFIRMED_USES
            and topic.confirmed_sessions
            >= self.MIN_CONFIRMED_SESSIONS
            and topic.recent.confirmed_uses
            >= self.MIN_RECENT_CONFIRMED_USES
        )

    def classify(self, topic):
        if not topic.has_observations:
            return MasteryStatus.NOT_OBSERVED

        if topic.lifetime.confirmed_uses == 0:
            return MasteryStatus.UNCONFIRMED

        if not self.has_sufficient_evidence(topic):
            return MasteryStatus.INSUFFICIENT_EVIDENCE

        accuracy = topic.recent.accuracy

        if accuracy is None:
            return MasteryStatus.INSUFFICIENT_EVIDENCE

        if accuracy < self.PRACTICE_THRESHOLD:
            return MasteryStatus.NEEDS_PRACTICE

        if (
            accuracy >= self.STRONG_THRESHOLD
            and not topic.has_assessment_mismatches
        ):
            return MasteryStatus.STRONG

        return MasteryStatus.DEVELOPING

    def evaluate_topic(self, topic):
        status = self.classify(topic)

        explanation = self.EXPLANATIONS[status]

        if topic.has_recurring_errors:
            explanation += (
                " Bu konuda farklı konuşmalarda "
                "tekrarlayan hatalar gözlemlendi."
            )

        if topic.has_assessment_mismatches:
            explanation += (
                " Bazı analizlerde raporlanan kullanımlarla "
                "doğrulanmış gözlemler arasında uyuşmazlık var."
            )

        if topic.lifetime.self_corrections:
            explanation += (
                " Bazı hatalarını kendi kendine "
                "düzeltebildiğin de gözlemlendi."
            )

        return TopicMastery(
            topic_id=topic.topic_id,
            topic_name=topic.topic_name,
            status=status,
            lifetime_accuracy=topic.lifetime.accuracy,
            recent_accuracy=topic.recent.accuracy,
            confirmed_uses=topic.lifetime.confirmed_uses,
            recent_confirmed_uses=topic.recent.confirmed_uses,
            confirmed_sessions=topic.confirmed_sessions,
            recurring_errors=topic.has_recurring_errors,
            assessment_mismatch=(
                topic.has_assessment_mismatches
            ),
            sufficient_evidence=(
                self.has_sufficient_evidence(topic)
            ),
            self_corrections=(
                topic.lifetime.self_corrections
            ),
            assisted_corrections=(
                topic.lifetime.assisted_corrections
            ),
            self_correction_rate=(
                topic.lifetime.self_correction_rate
            ),
            explanation_tr=explanation,
        )

    def evaluate_profile(self, profile):
        return [
            self.evaluate_topic(topic)
            for topic in profile.topics
        ]

    def get_summary(self, profile):
        evaluations = self.evaluate_profile(profile)

        by_status = {
            status.value: 0
            for status in MasteryStatus
        }

        for evaluation in evaluations:
            by_status[evaluation.status.value] += 1

        return {
            "total_topics": len(evaluations),
            "by_status": by_status,
            "recurring_error_topics": sum(
                item.recurring_errors
                for item in evaluations
            ),
            "assessment_mismatch_topics": sum(
                item.assessment_mismatch
                for item in evaluations
            ),
            "sufficient_evidence_topics": sum(
                item.sufficient_evidence
                for item in evaluations
            ),
        }


topic_mastery = TopicMasteryService()