from ..config import settings


class QuotaManager:
    def get_status(self, ratio):
        if ratio >= settings.quota_protection_ratio:
            return "protection"

        if ratio >= settings.quota_critical_ratio:
            return "critical"

        if ratio >= settings.quota_warning_ratio:
            return "warning"

        return "normal"

    def can_start_session(self, usage):
        return (
            usage["requests_today"]
            < settings.live_rpd_limit
            and usage["requests_last_minute"]
            < settings.live_rpm_limit
        )

    def evaluate(self, usage):
        rpm_ratio = (
            usage["requests_last_minute"]
            / settings.live_rpm_limit
        )

        tpm_ratio = (
            usage["estimated_audio_tpm"]
            / settings.live_tpm_limit
        )

        rpd_ratio = (
            usage["requests_today"]
            / settings.live_rpd_limit
        )

        remaining_requests = max(
            0,
            settings.live_rpd_limit
            - usage["requests_today"],
        )

        remaining_session_seconds = max(
            0,
            settings.max_session_minutes * 60
            - usage["session_seconds"],
        )

        remaining_goal_seconds = max(
            0,
            settings.daily_goal_minutes * 60
            - usage["daily_conversation_seconds"],
        )

        estimated_daily_minutes = (
            remaining_requests
            * settings.max_session_minutes
        )

        if usage["session_seconds"] > 0:
            estimated_daily_minutes += (
                remaining_session_seconds / 60
            )

        return {
            **usage,
            "limits": {
                "rpm": settings.live_rpm_limit,
                "tpm": settings.live_tpm_limit,
                "rpd": settings.live_rpd_limit,
            },
            "rpm_ratio": rpm_ratio,
            "tpm_ratio": tpm_ratio,
            "rpd_ratio": rpd_ratio,
            "remaining_requests": remaining_requests,
            "remaining_session_seconds": (
                remaining_session_seconds
            ),
            "remaining_goal_seconds": (
                remaining_goal_seconds
            ),
            "estimated_daily_minutes": round(
                estimated_daily_minutes,
                1,
            ),
            "daily_goal_minutes": (
                settings.daily_goal_minutes
            ),
            "status": self.get_status(
                max(rpm_ratio, tpm_ratio, rpd_ratio)
            ),
            "can_start_session": self.can_start_session(
                usage
            ),
        }


quota_manager = QuotaManager()