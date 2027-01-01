import asyncio
import logging

from .analysis_queue import analysis_queue


logger = logging.getLogger(__name__)


class AnalysisWorker:
    def __init__(
        self,
        queue=None,
        poll_seconds=10,
        conversation_is_active=None,
    ):
        self.queue = queue or analysis_queue

        if poll_seconds <= 0:
            raise ValueError(
                "Poll interval must be positive"
            )

        self.poll_seconds = poll_seconds

        self.conversation_is_active = (
            conversation_is_active
            or (lambda: False)
        )

    async def run_once(self):
        if self.conversation_is_active():
            return None

        return await asyncio.to_thread(
            self.queue.process_next
        )

    async def run(self, stop_event):
        logger.info(
            "Automatic analysis worker started"
        )

        try:
            while not stop_event.is_set():
                try:
                    result = await self.run_once()

                    if result is not None:
                        logger.info(
                            "Automatic analysis result: %s",
                            result.get("status"),
                        )

                except Exception:
                    logger.exception(
                        "Automatic analysis worker error"
                    )

                try:
                    await asyncio.wait_for(
                        stop_event.wait(),
                        timeout=self.poll_seconds,
                    )

                except asyncio.TimeoutError:
                    pass

        finally:
            logger.info(
                "Automatic analysis worker stopped"
            )