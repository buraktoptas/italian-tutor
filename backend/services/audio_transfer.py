import logging
import time

from contextlib import contextmanager

from google.genai import types

from ..config import settings


logger = logging.getLogger(__name__)


class AudioTransferError(RuntimeError):
    pass


class AudioTransfer:
    def __init__(
        self,
        client,
        sleep=None,
        clock=None,
    ):
        self.client = client
        self.sleep = sleep or time.sleep
        self.clock = clock or time.monotonic

        self.inline_max_bytes = (
            settings.analysis_audio_inline_max_bytes
        )

        self.upload_timeout = (
            settings.analysis_audio_upload_timeout_seconds
        )

        self.poll_interval = (
            settings.analysis_audio_poll_interval_seconds
        )

        if self.inline_max_bytes <= 0:
            raise ValueError(
                "Invalid inline audio limit"
            )

        if self.upload_timeout <= 0:
            raise ValueError(
                "Invalid upload timeout"
            )

        if self.poll_interval <= 0:
            raise ValueError(
                "Invalid poll interval"
            )

    def get_transfer_method(self, audio_info):
        if (
            audio_info.file_size_bytes
            <= self.inline_max_bytes
        ):
            return "inline"

        return "files_api"

    def create_inline_part(self, audio_info):
        return types.Part.from_bytes(
            data=audio_info.path.read_bytes(),
            mime_type=audio_info.mime_type,
        )

    def upload_audio(self, audio_info):
        return self.client.files.upload(
            file=audio_info.path,
            config=types.UploadFileConfig(
                mime_type=audio_info.mime_type,
            ),
        )

    def wait_until_ready(self, uploaded_file):
        deadline = (
            self.clock() + self.upload_timeout
        )

        current_file = uploaded_file

        while True:
            state = current_file.state

            if state == types.FileState.ACTIVE:
                return current_file

            if state == types.FileState.FAILED:
                raise AudioTransferError(
                    "Audio processing failed"
                )

            if state != types.FileState.PROCESSING:
                raise AudioTransferError(
                    f"Unexpected file state: {state}"
                )

            remaining = deadline - self.clock()

            if remaining <= 0:
                raise TimeoutError(
                    "Audio processing timed out"
                )

            self.sleep(
                min(self.poll_interval, remaining)
            )

            if self.clock() >= deadline:
                raise TimeoutError(
                    "Audio processing timed out"
                )

            current_file = self.client.files.get(
                name=uploaded_file.name,
            )

    def create_file_part(self, uploaded_file):
        if not uploaded_file.uri:
            raise AudioTransferError(
                "Uploaded audio URI is missing"
            )

        return types.Part.from_uri(
            file_uri=uploaded_file.uri,
            mime_type=uploaded_file.mime_type,
        )

    def delete_uploaded_file(self, file_name):
        try:
            self.client.files.delete(
                name=file_name,
            )

        except Exception:
            logger.warning(
                "Could not delete uploaded audio: %s",
                file_name,
                exc_info=True,
            )

    @contextmanager
    def prepare_audio(self, audio_info):
        method = self.get_transfer_method(
            audio_info
        )

        if method == "inline":
            yield self.create_inline_part(
                audio_info
            )

            return

        uploaded_file = self.upload_audio(
            audio_info
        )

        try:
            ready_file = self.wait_until_ready(
                uploaded_file
            )

            yield self.create_file_part(
                ready_file
            )

        finally:
            if uploaded_file.name:
                self.delete_uploaded_file(
                    uploaded_file.name
                )