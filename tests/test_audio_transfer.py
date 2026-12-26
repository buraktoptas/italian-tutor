import wave

from unittest.mock import MagicMock

import pytest

from google.genai import types

from backend.services.audio_preparation import (
    AudioPreparation,
)
from backend.services.audio_transfer import (
    AudioTransfer,
    AudioTransferError,
)


@pytest.fixture
def client():
    return MagicMock()


@pytest.fixture
def clock():
    return MagicMock(return_value=100)


@pytest.fixture
def sleep():
    return MagicMock()


@pytest.fixture
def transfer(client, clock, sleep):
    service = AudioTransfer(
        client=client,
        clock=clock,
        sleep=sleep,
    )

    service.inline_max_bytes = 10000000
    service.upload_timeout = 120
    service.poll_interval = 2

    return service


@pytest.fixture
def audio_info(tmp_path):
    path = tmp_path / "audio.wav"

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(
            b"\x00" * 32000
        )

    return AudioPreparation().inspect_audio(path)


@pytest.fixture
def uploaded_file():
    return types.File(
        name="files/test-audio",
        uri="https://example.com/files/test-audio",
        mime_type="audio/wav",
        state=types.FileState.ACTIVE,
    )


def test_inline_transfer_method(
    transfer,
    audio_info,
):
    assert (
        transfer.get_transfer_method(audio_info)
        == "inline"
    )


def test_files_api_transfer_method(
    transfer,
    audio_info,
):
    transfer.inline_max_bytes = 100

    assert (
        transfer.get_transfer_method(audio_info)
        == "files_api"
    )


def test_inline_size_boundary(
    transfer,
    audio_info,
):
    transfer.inline_max_bytes = (
        audio_info.file_size_bytes
    )

    assert (
        transfer.get_transfer_method(audio_info)
        == "inline"
    )


def test_inline_audio_content(
    transfer,
    audio_info,
):
    part = transfer.create_inline_part(
        audio_info
    )

    assert part.inline_data.mime_type == (
        "audio/wav"
    )

    assert part.inline_data.data == (
        audio_info.path.read_bytes()
    )


def test_inline_does_not_upload(
    transfer,
    audio_info,
    client,
):
    with transfer.prepare_audio(
        audio_info
    ) as part:
        assert part.inline_data is not None

    client.files.upload.assert_not_called()
    client.files.delete.assert_not_called()


def test_upload_audio(
    transfer,
    audio_info,
    client,
    uploaded_file,
):
    client.files.upload.return_value = (
        uploaded_file
    )

    result = transfer.upload_audio(
        audio_info
    )

    assert result == uploaded_file

    client.files.upload.assert_called_once()

    kwargs = client.files.upload.call_args.kwargs

    assert kwargs["file"] == audio_info.path

    assert kwargs["config"].mime_type == (
        "audio/wav"
    )


def test_active_file_ready_immediately(
    transfer,
    uploaded_file,
    client,
    sleep,
):
    result = transfer.wait_until_ready(
        uploaded_file
    )

    assert result == uploaded_file

    client.files.get.assert_not_called()
    sleep.assert_not_called()


def test_processing_file_becomes_active(
    transfer,
    uploaded_file,
    client,
    sleep,
):
    processing_file = uploaded_file.model_copy(
        update={
            "state": types.FileState.PROCESSING,
        }
    )

    client.files.get.return_value = (
        uploaded_file
    )

    result = transfer.wait_until_ready(
        processing_file
    )

    assert result.state == types.FileState.ACTIVE

    sleep.assert_called_once_with(2)

    client.files.get.assert_called_once_with(
        name=uploaded_file.name,
    )


def test_failed_file_rejected(
    transfer,
    uploaded_file,
):
    failed_file = uploaded_file.model_copy(
        update={
            "state": types.FileState.FAILED,
        }
    )

    with pytest.raises(
        AudioTransferError,
        match="processing failed",
    ):
        transfer.wait_until_ready(failed_file)


def test_unexpected_file_state(
    transfer,
    uploaded_file,
):
    invalid_file = uploaded_file.model_copy(
        update={"state": None}
    )

    with pytest.raises(
        AudioTransferError,
        match="Unexpected file state",
    ):
        transfer.wait_until_ready(invalid_file)


def test_processing_timeout(
    transfer,
    uploaded_file,
    clock,
):
    processing_file = uploaded_file.model_copy(
        update={
            "state": types.FileState.PROCESSING,
        }
    )

    clock.side_effect = [100, 221]

    with pytest.raises(
        TimeoutError,
        match="timed out",
    ):
        transfer.wait_until_ready(
            processing_file
        )


def test_create_file_part(
    transfer,
    uploaded_file,
):
    part = transfer.create_file_part(
        uploaded_file
    )

    assert part.file_data.file_uri == (
        uploaded_file.uri
    )

    assert part.file_data.mime_type == (
        "audio/wav"
    )


def test_missing_file_uri(
    transfer,
    uploaded_file,
):
    invalid_file = uploaded_file.model_copy(
        update={"uri": None}
    )

    with pytest.raises(
        AudioTransferError,
        match="URI is missing",
    ):
        transfer.create_file_part(invalid_file)


def test_uploaded_file_deleted_after_success(
    transfer,
    audio_info,
    client,
    uploaded_file,
):
    transfer.inline_max_bytes = 100

    client.files.upload.return_value = (
        uploaded_file
    )

    with transfer.prepare_audio(
        audio_info
    ) as part:
        assert part.file_data.file_uri == (
            uploaded_file.uri
        )

        client.files.delete.assert_not_called()

    client.files.delete.assert_called_once_with(
        name=uploaded_file.name,
    )


def test_uploaded_file_deleted_after_analysis_error(
    transfer,
    audio_info,
    client,
    uploaded_file,
):
    transfer.inline_max_bytes = 100

    client.files.upload.return_value = (
        uploaded_file
    )

    with pytest.raises(
        RuntimeError,
        match="Analysis failed",
    ):
        with transfer.prepare_audio(audio_info):
            raise RuntimeError(
                "Analysis failed"
            )

    client.files.delete.assert_called_once_with(
        name=uploaded_file.name,
    )


def test_uploaded_file_deleted_after_processing_error(
    transfer,
    audio_info,
    client,
    uploaded_file,
):
    transfer.inline_max_bytes = 100

    failed_file = uploaded_file.model_copy(
        update={
            "state": types.FileState.FAILED,
        }
    )

    client.files.upload.return_value = (
        failed_file
    )

    with pytest.raises(AudioTransferError):
        with transfer.prepare_audio(audio_info):
            pass

    client.files.delete.assert_called_once_with(
        name=uploaded_file.name,
    )


def test_cleanup_failure_does_not_hide_result(
    transfer,
    audio_info,
    client,
    uploaded_file,
):
    transfer.inline_max_bytes = 100

    client.files.upload.return_value = (
        uploaded_file
    )

    client.files.delete.side_effect = (
        RuntimeError("Delete failed")
    )

    with transfer.prepare_audio(
        audio_info
    ) as part:
        assert part.file_data is not None


def test_upload_failure(
    transfer,
    audio_info,
    client,
):
    transfer.inline_max_bytes = 100

    client.files.upload.side_effect = (
        RuntimeError("Upload failed")
    )

    with pytest.raises(
        RuntimeError,
        match="Upload failed",
    ):
        with transfer.prepare_audio(audio_info):
            pass

    client.files.delete.assert_not_called()


def test_original_audio_preserved(
    transfer,
    audio_info,
):
    original = audio_info.path.read_bytes()

    with transfer.prepare_audio(audio_info):
        pass

    assert audio_info.path.read_bytes() == original