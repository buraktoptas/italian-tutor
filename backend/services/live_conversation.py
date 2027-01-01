import asyncio
from contextlib import suppress

from fastapi import WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types

from ..config import settings
from ..prompts.conversation import CONVERSATION_PROMPT
from .quota_manager import quota_manager
from .session_recorder import SessionRecorder
from .session_storage import session_storage
from .transcript_manager import TranscriptManager
from .usage_tracker import usage_tracker
from .conversation_guidance import conversation_guidance

conversation_lock = asyncio.Lock()


class LiveConversationService:
    def __init__(self):
        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options={"api_version": "v1beta"},
        )

        self.session_id = None
        self.recorder = None
        self.transcript = TranscriptManager()

        self.status = "interrupted"
        self.end_reason = "connection_closed"

        self.guidance = None
        self.guidance_error = None
        self.system_instruction = CONVERSATION_PROMPT
        
    def prepare_guidance(self):
        self.guidance = None
        self.guidance_error = None
        self.system_instruction = CONVERSATION_PROMPT

        try:
            guidance = (
                conversation_guidance.build_guidance()
            )

            instruction = (
                conversation_guidance.build_instruction(
                    CONVERSATION_PROMPT,
                    guidance,
                )
            )

            self.guidance = guidance
            self.system_instruction = instruction

        except Exception as error:
            self.guidance_error = type(error).__name__

            print(
                "Adaptive guidance unavailable. "
                "Using standard conversation prompt. "
                f"Error: {self.guidance_error}"
            )

    def get_guidance_metadata(self):
        guidance = self.guidance

        if self.guidance_error is not None:
            status = "fallback"

        elif (
            guidance is not None
            and guidance.adaptive_enabled
        ):
            status = "adaptive"

        else:
            status = "general"

        return {
            "status": status,
            "guidance": (
                guidance.model_dump(mode="json")
                if guidance is not None
                else None
            ),
            "target_topic_ids": (
                guidance.target_topic_ids
                if guidance is not None
                else []
            ),
            "prompt_characters": len(
                self.system_instruction
            ),
            "additional_prompt_characters": (
                len(self.system_instruction)
                - len(CONVERSATION_PROMPT)
            ),
            "error_type": self.guidance_error,
        }

    def get_config(self):
        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=self.system_instruction,
            input_audio_transcription={},
            output_audio_transcription={},
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    disabled=False,
                    silence_duration_ms=1500,
                    prefix_padding_ms=300,
                ),
            ),
        )

    def get_timestamp(self):
        return round(
            self.recorder.elapsed_seconds(),
            3,
        )

    def record_event(self, event_type, **data):
        session_storage.append_event(
            self.session_id,
            {
                "type": event_type,
                "timestamp": self.get_timestamp(),
                **data,
            },
        )

    def save_transcript(self):
        session_storage.save_transcript(
            self.session_id,
            self.transcript.get_messages(),
        )

    def record_transcription(self, speaker, text):
        message = self.transcript.add_fragment(
            speaker,
            text,
            self.get_timestamp(),
        )

        if message is None:
            return

        self.record_event(
            "transcription",
            speaker=speaker,
            message_id=message["message_id"],
            text=text,
        )

        self.save_transcript()

    def record_user_audio(self, audio):
        offset = self.recorder.user_bytes

        self.recorder.write_user_audio(audio)

        self.record_event(
            "audio_chunk",
            speaker="user",
            byte_offset=offset,
            byte_length=len(audio),
            audio_start_seconds=round(
                offset / 32000,
                3,
            ),
            audio_duration_seconds=round(
                len(audio) / 32000,
                3,
            ),
        )

    def record_tutor_audio(self, audio):
        offset = self.recorder.tutor_bytes

        self.recorder.write_tutor_audio(audio)

        self.record_event(
            "audio_chunk",
            speaker="assistant",
            byte_offset=offset,
            byte_length=len(audio),
            audio_start_seconds=round(
                offset / 48000,
                3,
            ),
            audio_duration_seconds=round(
                len(audio) / 48000,
                3,
            ),
        )

    def start_recording(self):
        self.session_id = session_storage.create_session(
            mode="free_conversation",
            model=settings.gemini_live_model,
        )

        session_path = session_storage.get_session_path(
            self.session_id
        )

        self.recorder = SessionRecorder(session_path)
        self.recorder.start()

        session_storage.update_metadata(
            self.session_id,
            {
                "recording_finalized": False,
                "conversation_guidance": (
                    self.get_guidance_metadata()
                ),
            },
        )

        self.record_event("session_started")

    def finish_recording(self):
        if self.session_id is None:
            return

        duration = (
            self.recorder.elapsed_seconds()
            if self.recorder is not None
            else 0
        )

        audio_stats = {}

        try:
            self.transcript.finish_session()
            self.save_transcript()

            if self.recorder is not None:
                self.record_event(
                    "session_ended",
                    status=self.status,
                    end_reason=self.end_reason,
                )

        finally:
            try:
                if self.recorder is not None:
                    audio_stats = self.recorder.stop()

            finally:
                session_storage.finish_session(
                    session_id=self.session_id,
                    duration_seconds=duration,
                    status=self.status,
                    end_reason=self.end_reason,
                    usage=usage_tracker.latest_usage,
                )

                session_storage.update_metadata(
                    self.session_id,
                    {
                        "audio": audio_stats,
                        "message_count": len(
                            self.transcript.get_messages()
                        ),
                        "user_message_count": len(
                            self.transcript.get_user_messages()
                        ),
                        "tutor_message_count": len(
                            self.transcript.get_tutor_messages()
                        ),
                    },
                )

        session_storage.update_metadata(
            self.session_id,
            {
                "recording_finalized": True,
            },
        )

    async def receive_from_browser(self, websocket, session):
        while True:
            message = await websocket.receive()

            if message["type"] == "websocket.disconnect":
                self.status = "interrupted"
                self.end_reason = "browser_disconnected"
                return

            audio = message.get("bytes")

            if audio:
                self.record_user_audio(audio)

                await session.send_realtime_input(
                    audio=types.Blob(
                        data=audio,
                        mime_type="audio/pcm;rate=16000",
                    )
                )

                usage_tracker.register_audio(len(audio))

            elif message.get("text") == "stop":
                self.status = "completed"
                self.end_reason = "user_stopped"

                self.record_event("user_stop_requested")

                return

    async def receive_from_gemini(self, websocket, session):
        while True:
            async for response in session.receive():
                content = response.server_content

                if content:
                    if content.interrupted:
                        self.transcript.interrupt()
                        self.save_transcript()

                        self.record_event("interrupted")

                        await websocket.send_json({
                            "type": "interrupted",
                        })

                    if content.input_transcription:
                        text = content.input_transcription.text

                        self.record_transcription(
                            "user",
                            text,
                        )

                        await websocket.send_json({
                            "type": "transcription",
                            "speaker": "user",
                            "text": text,
                        })

                    if content.output_transcription:
                        text = content.output_transcription.text

                        self.record_transcription(
                            "assistant",
                            text,
                        )

                        await websocket.send_json({
                            "type": "transcription",
                            "speaker": "assistant",
                            "text": text,
                        })

                if response.data:
                    self.record_tutor_audio(response.data)

                    await websocket.send_bytes(
                        response.data
                    )

                if content and content.turn_complete:
                    self.transcript.finish_turn()
                    self.save_transcript()

                    self.record_event("turn_complete")

                    await websocket.send_json({
                        "type": "turn_complete",
                    })

                if response.usage_metadata:
                    usage_tracker.register_usage(
                        response.usage_metadata
                    )

                    self.record_event(
                        "usage",
                        data=usage_tracker.latest_usage,
                    )

                    await websocket.send_json({
                        "type": "usage",
                        "data": usage_tracker.latest_usage,
                    })

    async def monitor_usage(self, websocket):
        while True:
            usage = quota_manager.evaluate(
                usage_tracker.snapshot()
            )

            await websocket.send_json({
                "type": "quota",
                "data": usage,
            })

            if usage["remaining_session_seconds"] <= 0:
                self.status = "completed"
                self.end_reason = "maximum_duration_reached"

                self.record_event(
                    "maximum_duration_reached"
                )

                await websocket.send_json({
                    "type": "error",
                    "message": "Durata massima raggiunta.",
                })

                return

            await asyncio.sleep(1)

    async def run(self, websocket: WebSocket):
        session_started = False
        lock_acquired = False

        try:
            if conversation_lock.locked():
                await websocket.send_json({
                    "type": "error",
                    "message": "Una conversazione è già in corso.",
                })

                return

            await conversation_lock.acquire()
            lock_acquired = True

            usage = usage_tracker.snapshot()

            if not quota_manager.can_start_session(usage):
                await websocket.send_json({
                    "type": "error",
                    "message": "Limite API raggiunto.",
                })

                return

            await asyncio.to_thread(
                self.prepare_guidance
            )

            usage_tracker.register_request()

            async with self.client.aio.live.connect(
                model=settings.gemini_live_model,
                config=self.get_config(),
            ) as session:

                usage_tracker.start_session()
                session_started = True

                self.start_recording()

                await websocket.send_json({
                    "type": "connected",
                    "session_id": self.session_id,
                })

                await session.send_realtime_input(
                    text="Saluta lo studente e inizia la conversazione."
                )

                tasks = [
                    asyncio.create_task(
                        self.receive_from_browser(
                            websocket,
                            session,
                        )
                    ),
                    asyncio.create_task(
                        self.receive_from_gemini(
                            websocket,
                            session,
                        )
                    ),
                    asyncio.create_task(
                        self.monitor_usage(websocket)
                    ),
                ]

                try:
                    done, _ = await asyncio.wait(
                        tasks,
                        return_when=asyncio.FIRST_COMPLETED,
                    )

                    for task in done:
                        task.result()

                finally:
                    for task in tasks:
                        task.cancel()

                    await asyncio.gather(
                        *tasks,
                        return_exceptions=True,
                    )

        except WebSocketDisconnect:
            self.status = "interrupted"
            self.end_reason = "websocket_disconnected"

        except asyncio.CancelledError:
            self.status = "interrupted"
            self.end_reason = "server_cancelled"
            raise

        except Exception as error:
            self.status = "failed"
            self.end_reason = "technical_error"

            print(f"Live conversation error: {error}")

            if self.session_id is not None:
                with suppress(Exception):
                    self.record_event(
                        "error",
                        error_type=type(error).__name__,
                    )

            with suppress(Exception):
                await websocket.send_json({
                    "type": "error",
                    "message": "Errore durante la conversazione.",
                })

        finally:
            try:
                if self.session_id is not None:
                    try:
                        self.finish_recording()

                    except Exception as error:
                        print(f"Recording error: {error}")

                        with suppress(Exception):
                            await websocket.send_json({
                                "type": "error",
                                "message": "Errore durante il salvataggio.",
                            })

            finally:
                try:
                    if session_started:
                        usage_tracker.finish_session()

                finally:
                    try:
                        await self.client.aio.aclose()

                    finally:
                        if lock_acquired:
                            conversation_lock.release()

                        with suppress(Exception):
                            await websocket.close()