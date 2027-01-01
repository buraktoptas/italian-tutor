import asyncio

from unittest.mock import MagicMock

import pytest

from backend.services.analysis_worker import (
    AnalysisWorker,
)


def test_invalid_poll_interval():
    with pytest.raises(ValueError):
        AnalysisWorker(
            queue=MagicMock(),
            poll_seconds=0,
        )


def test_process_next():
    queue = MagicMock()

    queue.process_next.return_value = {
        "status": "completed",
    }

    worker = AnalysisWorker(
        queue=queue,
    )

    result = asyncio.run(
        worker.run_once()
    )

    assert result["status"] == "completed"

    queue.process_next.assert_called_once()


def test_worker_waits_during_conversation():
    queue = MagicMock()

    worker = AnalysisWorker(
        queue=queue,
        conversation_is_active=lambda: True,
    )

    result = asyncio.run(
        worker.run_once()
    )

    assert result is None

    queue.process_next.assert_not_called()


def test_worker_empty_queue():
    queue = MagicMock()

    queue.process_next.return_value = None

    worker = AnalysisWorker(
        queue=queue,
    )

    assert asyncio.run(
        worker.run_once()
    ) is None


def test_worker_stops_when_requested():
    queue = MagicMock()

    worker = AnalysisWorker(
        queue=queue,
    )

    async def scenario():
        stop_event = asyncio.Event()

        stop_event.set()

        await worker.run(stop_event)

    asyncio.run(scenario())

    queue.process_next.assert_not_called()


def test_worker_processes_and_stops():
    queue = MagicMock()

    worker = AnalysisWorker(
        queue=queue,
        poll_seconds=0.01,
    )

    async def scenario():
        stop_event = asyncio.Event()

        loop = asyncio.get_running_loop()

        def process():
            loop.call_soon_threadsafe(
                stop_event.set
            )

            return {
                "status": "completed",
            }

        queue.process_next.side_effect = (
            process
        )

        await asyncio.wait_for(
            worker.run(stop_event),
            timeout=2,
        )

    asyncio.run(scenario())

    queue.process_next.assert_called_once()


def test_worker_survives_queue_error():
    queue = MagicMock()

    worker = AnalysisWorker(
        queue=queue,
        poll_seconds=0.01,
    )

    async def scenario():
        stop_event = asyncio.Event()

        loop = asyncio.get_running_loop()

        def successful_process():
            loop.call_soon_threadsafe(
                stop_event.set
            )

            return {
                "status": "completed",
            }

        def process():
            if queue.process_next.call_count == 1:
                raise RuntimeError(
                    "Temporary queue error"
                )

            return successful_process()

        queue.process_next.side_effect = (
            process
        )

        await asyncio.wait_for(
            worker.run(stop_event),
            timeout=2,
        )

    asyncio.run(scenario())

    assert queue.process_next.call_count == 2