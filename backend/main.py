import asyncio

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings

from .routes.sessions import (
    router as sessions_router,
)
from .routes.spoken import (
    router as spoken_router,
)
from .routes.lessons import router as lessons_router
from .routes.vocabulary import router as vocabulary_router
from .routes.daily_plan import router as daily_plan_router
from .routes.progress import router as progress_router

from .services.analysis_queue import analysis_queue
from .services.analysis_worker import AnalysisWorker

from .services.live_conversation import (
    LiveConversationService,
    conversation_lock,
)

from .services.quota_manager import quota_manager
from .services.usage_tracker import usage_tracker


BASE_DIR = Path(__file__).resolve().parent.parent

FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app):
    stop_event = asyncio.Event()

    worker_task = None

    if settings.analysis_auto_enabled:
        await asyncio.to_thread(
            analysis_queue.recover_interrupted_analyses
        )

        worker = AnalysisWorker(
            poll_seconds=(
                settings.analysis_queue_poll_seconds
            ),
            conversation_is_active=(
                conversation_lock.locked
            ),
        )

        worker_task = asyncio.create_task(
            worker.run(stop_event)
        )

    try:
        yield

    finally:
        if worker_task is not None:
            stop_event.set()

            await worker_task


app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
)


app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR),
    name="static",
)


app.include_router(sessions_router)
app.include_router(spoken_router)
app.include_router(lessons_router)
app.include_router(vocabulary_router)
app.include_router(daily_plan_router)
app.include_router(progress_router)


@app.get("/")
def index():
    return FileResponse(
        FRONTEND_DIR / "index.html"
    )


@app.get("/api/usage")
async def usage():
    return quota_manager.evaluate(
        usage_tracker.snapshot()
    )


@app.get("/api/analysis/queue")
def get_analysis_queue():
    return {
        "automatic_analysis_enabled": (
            settings.analysis_auto_enabled
        ),
        **analysis_queue.get_status(),
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
    }


@app.websocket("/ws/conversation")
async def conversation(
    websocket: WebSocket,
):
    await websocket.accept()

    service = LiveConversationService()

    await service.run(websocket)