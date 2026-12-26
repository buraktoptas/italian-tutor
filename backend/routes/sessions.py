from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..services.session_storage import session_storage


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