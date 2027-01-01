from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..services.session_storage import session_storage
from ..config import settings

from ..services.analysis_queue import analysis_queue
from ..services.analysis_runner import analysis_lock
from ..services.analysis_storage import analysis_storage

router = APIRouter(
    prefix="/api/sessions",
    tags=["sessions"],
)


def get_existing_session(session_id: UUID):
    session_id = str(session_id)

    session_path = session_storage.get_session_path(
        session_id
    )

    if not (session_path / "metadata.json").is_file():
        raise HTTPException(
            status_code=404,
            detail="Session not found",
        )

    return session_id, session_path


@router.get("")
async def list_sessions():
    sessions = session_storage.list_sessions()

    return {
        "total": len(sessions),
        "sessions": sessions,
    }


@router.get("/{session_id}")
async def get_session(session_id: UUID):
    session_id, _ = get_existing_session(
        session_id
    )

    return session_storage.get_metadata(
        session_id
    )


@router.get("/{session_id}/transcript")
async def get_transcript(session_id: UUID):
    session_id, _ = get_existing_session(
        session_id
    )

    messages = session_storage.get_transcript(
        session_id
    )

    return {
        "session_id": session_id,
        "message_count": len(messages),
        "messages": messages,
    }


@router.get("/{session_id}/audio/{speaker}")
async def get_audio(session_id: UUID, speaker: str):
    session_id, session_path = get_existing_session(
        session_id
    )

    filenames = {
        "user": "user_audio.wav",
        "tutor": "tutor_audio.wav",
    }

    if speaker not in filenames:
        raise HTTPException(
            status_code=400,
            detail="Invalid speaker",
        )

    metadata = session_storage.get_metadata(
        session_id
    )

    if metadata["status"] == "in_progress":
        raise HTTPException(
            status_code=409,
            detail="Session is still in progress",
        )

    audio_path = session_path / filenames[speaker]

    if not audio_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Audio file not found",
        )

    return FileResponse(
        audio_path,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store"},
    )
    
@router.get("/{session_id}/analysis")
def get_session_analysis(session_id: UUID):
    session_id, _ = get_existing_session(
        session_id
    )

    metadata = session_storage.get_metadata(
        session_id
    )

    version = metadata.get("analysis_version")

    if version is None:
        raise HTTPException(
            status_code=404,
            detail="Analysis not available",
        )

    try:
        record = analysis_storage.get_analysis(
            session_id,
            version=version,
        )

    except (OSError, ValueError):
        raise HTTPException(
            status_code=500,
            detail="Stored analysis could not be read",
        )

    if (
        record is None
        or record.session_id != session_id
    ):
        raise HTTPException(
            status_code=500,
            detail="Invalid stored analysis",
        )

    return {
        "version": version,
        "record": record.model_dump(
            mode="json"
        ),
    }


@router.post(
    "/{session_id}/analysis/retry",
    status_code=202,
)
def retry_session_analysis(session_id: UUID):
    session_id, _ = get_existing_session(
        session_id
    )

    if not settings.analysis_auto_enabled:
        raise HTTPException(
            status_code=409,
            detail="Automatic analysis is disabled",
        )

    if not analysis_lock.acquire(
        blocking=False
    ):
        raise HTTPException(
            status_code=409,
            detail="Another analysis is running",
        )

    try:
        metadata = session_storage.get_metadata(
            session_id
        )

        if metadata.get("analysis_status") != "failed":
            raise HTTPException(
                status_code=409,
                detail="Only failed analyses can be retried",
            )

        candidate = {
            **metadata,
            "analysis_status": "pending",
        }

        if not analysis_queue.is_eligible(
            candidate
        ):
            raise HTTPException(
                status_code=409,
                detail="Session is not eligible for analysis",
            )

        session_storage.update_metadata(
            session_id,
            {
                "analysis_status": "pending",
                "analysis_error": None,
                "analysis_failed_at": None,
                "analysis_manual_requested_at": (
                    session_storage.utc_now()
                ),
            },
        )

        return {
            "session_id": session_id,
            "analysis_status": "pending",
        }

    finally:
        analysis_lock.release()