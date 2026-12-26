from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .routes.sessions import router as sessions_router
from .services.live_conversation import LiveConversationService
from .services.quota_manager import quota_manager
from .services.usage_tracker import usage_tracker


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(title=settings.app_name)

app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR),
    name="static",
)

app.include_router(sessions_router)


@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/usage")
async def usage():
    return quota_manager.evaluate(
        usage_tracker.snapshot()
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.websocket("/ws/conversation")
async def conversation(websocket: WebSocket):
    await websocket.accept()

    service = LiveConversationService()
    await service.run(websocket)