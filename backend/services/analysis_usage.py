import json
import time

from datetime import datetime
from pathlib import Path
from threading import RLock
from uuid import uuid4
from zoneinfo import ZoneInfo

from ..config import settings


BASE_DIR = Path(__file__).resolve().parents[2]


class AnalysisQuotaError(RuntimeError):
    pass


class AnalysisUsage:
    def __init__(self, path=None, clock=None):
        self.path = Path(
            path or BASE_DIR / "data" / "analysis_usage.json"
        )

        self.clock = clock or time.time
        self.lock = RLock()

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.data = self.load()

    def load(self):
        if not self.path.exists():
            return {
                "requests": [],
                "blocked_until": {},
            }

        return json.loads(
            self.path.read_text(encoding="utf-8")
        )

    def save(self):
        temporary_path = self.path.with_suffix(".tmp")

        temporary_path.write_text(
            json.dumps(
                self.data,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        temporary_path.replace(self.path)

    def get_day(self, timestamp=None):
        if timestamp is None:
            timestamp = self.clock()

        return datetime.fromtimestamp(
            timestamp,
            tz=ZoneInfo("America/Los_Angeles"),
        ).date().isoformat()

    def get_limits(self, model):
        if model == settings.gemini_analysis_model:
            return {
                "rpm": settings.analysis_rpm_limit,
                "tpm": settings.analysis_tpm_limit,
                "rpd": settings.analysis_rpd_limit,
            }

        if model == settings.gemini_analysis_fallback_model:
            return {
                "rpm": settings.analysis_fallback_rpm_limit,
                "tpm": settings.analysis_fallback_tpm_limit,
                "rpd": settings.analysis_fallback_rpd_limit,
            }

        if model == (
            settings.gemini_analysis_secondary_fallback_model
        ):
            return {
                "rpm": (
                    settings.analysis_secondary_fallback_rpm_limit
                ),
                "tpm": (
                    settings.analysis_secondary_fallback_tpm_limit
                ),
                "rpd": (
                    settings.analysis_secondary_fallback_rpd_limit
                ),
            }

        raise ValueError(
            f"Unknown analysis model: {model}"
        )

    def snapshot(self, model):
        with self.lock:
            now = self.clock()
            today = self.get_day(now)

            limits = self.get_limits(model)

            requests = [
                request
                for request in self.data["requests"]
                if request["model"] == model
            ]

            daily_requests = [
                request
                for request in requests
                if self.get_day(request["timestamp"]) == today
            ]

            recent_requests = [
                request
                for request in requests
                if now - 60 < request["timestamp"] <= now
            ]

            recent_input_tokens = sum(
                request["usage"].get(
                    "prompt_token_count",
                    0,
                )
                for request in recent_requests
            )

            daily_usage = {
                key: sum(
                    request["usage"].get(key, 0)
                    for request in daily_requests
                )
                for key in [
                    "prompt_token_count",
                    "candidates_token_count",
                    "thoughts_token_count",
                    "total_token_count",
                ]
            }

            blocked_until = self.data[
                "blocked_until"
            ].get(model, 0)

            cooldown_seconds = max(
                0,
                blocked_until - now,
            )

            remaining_rpm = max(
                0,
                limits["rpm"] - len(recent_requests),
            )

            remaining_rpd = max(
                0,
                limits["rpd"] - len(daily_requests),
            )

            remaining_tpm = max(
                0,
                limits["tpm"] - recent_input_tokens,
            )

            return {
                "model": model,
                "limits": limits,
                "requests_last_minute": len(recent_requests),
                "requests_today": len(daily_requests),
                "successful_requests_today": sum(
                    request["status"] == "completed"
                    for request in daily_requests
                ),
                "failed_requests_today": sum(
                    request["status"] == "failed"
                    for request in daily_requests
                ),
                "input_tokens_last_minute": recent_input_tokens,
                "daily_usage": daily_usage,
                "remaining_rpm": remaining_rpm,
                "remaining_rpd": remaining_rpd,
                "remaining_tpm": remaining_tpm,
                "cooldown_seconds": cooldown_seconds,
                "can_request": (
                    remaining_rpm > 0
                    and remaining_rpd > 0
                    and remaining_tpm > 0
                    and cooldown_seconds == 0
                ),
            }

    def can_request(self, model):
        return self.snapshot(model)["can_request"]

    def register_request(self, model):
        with self.lock:
            if not self.can_request(model):
                raise AnalysisQuotaError(
                    "Analysis quota temporarily unavailable"
                )

            request_id = str(uuid4())

            self.data["requests"].append(
                {
                    "request_id": request_id,
                    "model": model,
                    "timestamp": self.clock(),
                    "status": "processing",
                    "usage": {},
                    "error_code": None,
                }
            )

            self.save()

            return request_id

    def finish_request(
        self,
        request_id,
        usage=None,
        error_code=None,
        success=True,
    ):
        with self.lock:
            request = next(
                (
                    request
                    for request in self.data["requests"]
                    if request["request_id"] == request_id
                ),
                None,
            )

            if request is None:
                raise ValueError("Unknown request ID")

            if request["status"] != "processing":
                raise ValueError("Request already finished")

            request["status"] = (
                "completed" if success else "failed"
            )

            request["usage"] = usage or {}
            request["error_code"] = error_code

            cooldown_seconds = 0

            if error_code == 429:
                cooldown_seconds = (
                    settings.analysis_quota_cooldown_seconds
                )

            elif error_code == 503:
                cooldown_seconds = (
                    settings.analysis_server_cooldown_seconds
                )

            if cooldown_seconds > 0:
                model = request["model"]

                blocked_until = self.data[
                    "blocked_until"
                ].get(model, 0)

                self.data["blocked_until"][model] = max(
                    blocked_until,
                    self.clock() + cooldown_seconds,
                )

            self.save()

    def get_all_usage(self):
        models = dict.fromkeys(
            model
            for model in [
                settings.gemini_analysis_model,
                settings.gemini_analysis_fallback_model,
                settings.gemini_analysis_secondary_fallback_model,
            ]
            if model
        )

        return [
            self.snapshot(model)
            for model in models
        ]


analysis_usage = AnalysisUsage()