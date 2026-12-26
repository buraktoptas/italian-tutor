from datetime import datetime, timezone

import pytest

from backend.models.analysis import AnalysisRecord
from backend.services.analysis_storage import AnalysisStorage
from backend.services.session_storage import SessionStorage


@pytest.fixture
def storage(tmp_path):
    return SessionStorage(
        tmp_path / "sessions"
    )


@pytest.fixture
def analysis_storage(storage):
    return AnalysisStorage(storage)


@pytest.fixture
def session_id(storage):
    session_id = storage.create_session()

    storage.finish_session(
        session_id,
        duration_seconds=120,
    )

    return session_id


def create_record(
    session_id,
    model="test-model",
    prompt_version="1.0",
    audio_analyzed=False,
):
    skill = {
        "confidence": 0.5,
        "explanation_tr": "Test değerlendirmesi.",
    }

    return AnalysisRecord(
        session_id=session_id,
        model=model,
        created_at=datetime.now(
            timezone.utc
        ).isoformat(),
        prompt_version=prompt_version,
        audio_analyzed=audio_analyzed,
        usage={
            "prompt_token_count": 2000,
            "candidates_token_count": 1000,
            "total_token_count": 3000,
        },
        result={
            "title_it": "Conversazione di prova",
            "summary_it": "Una conversazione di prova.",
            "summary_tr": "Test konuşması.",
            "assessment": {
                "confidence": 0.5,
                "grammar": skill.copy(),
                "vocabulary": skill.copy(),
                "naturalness": skill.copy(),
                "fluency": skill.copy(),
                "comprehension": skill.copy(),
                "pronunciation": {
                    "confidence": 0,
                    "explanation_tr": "Ses mevcut değil.",
                },
                "fluency_metrics": {},
                "overall_feedback_tr": "Test.",
            },
            "next_conversation_guidance_it": (
                "Continua la conversazione."
            ),
        },
    )


def test_start_analysis(
    analysis_storage,
    session_id,
):
    metadata = analysis_storage.start_analysis(
        session_id
    )

    assert metadata["analysis_status"] == "processing"
    assert metadata["analysis_attempts"] == 1
    assert metadata["analysis_started_at"] is not None
    assert metadata["analysis_error"] is None


def test_cannot_analyze_active_session(
    analysis_storage,
    storage,
):
    session_id = storage.create_session()

    with pytest.raises(
        ValueError,
        match="active conversation",
    ):
        analysis_storage.start_analysis(session_id)


def test_cannot_start_processing_analysis(
    analysis_storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    with pytest.raises(
        ValueError,
        match="already in progress",
    ):
        analysis_storage.start_analysis(session_id)


def test_save_analysis(
    analysis_storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    record = create_record(session_id)

    version = analysis_storage.save_analysis(
        record
    )

    assert version == 1

    path = analysis_storage.get_version_path(
        session_id,
        version,
    )

    assert path.is_file()


def test_save_updates_metadata(
    analysis_storage,
    storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    record = create_record(session_id)

    analysis_storage.save_analysis(record)

    metadata = storage.get_metadata(session_id)

    assert metadata["analysis_status"] == "completed"
    assert metadata["analysis_version"] == 1
    assert metadata["analysis_model"] == record.model
    assert metadata["analysis_prompt_version"] == "1.0"
    assert metadata["analysis_schema_version"] == record.schema_version
    assert metadata["analysis_completed_at"] is not None
    assert metadata["analysis_usage"] == record.usage
    assert metadata["analysis_error"] is None


def test_save_without_start(
    analysis_storage,
    session_id,
):
    record = create_record(session_id)

    with pytest.raises(
        ValueError,
        match="not been started",
    ):
        analysis_storage.save_analysis(record)


def test_get_analysis(
    analysis_storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    record = create_record(session_id)

    analysis_storage.save_analysis(record)

    loaded = analysis_storage.get_analysis(
        session_id
    )

    assert isinstance(loaded, AnalysisRecord)
    assert loaded == record


def test_get_missing_analysis(
    analysis_storage,
    session_id,
):
    result = analysis_storage.get_analysis(
        session_id
    )

    assert result is None


def test_empty_versions(
    analysis_storage,
    session_id,
):
    assert analysis_storage.list_versions(
        session_id
    ) == []


def test_multiple_versions(
    analysis_storage,
    session_id,
):
    for model in ["model-1", "model-2", "model-3"]:
        analysis_storage.start_analysis(session_id)

        analysis_storage.save_analysis(
            create_record(
                session_id,
                model=model,
            )
        )

    assert analysis_storage.list_versions(
        session_id
    ) == [1, 2, 3]


def test_get_latest_version(
    analysis_storage,
    session_id,
):
    for model in ["model-1", "model-2"]:
        analysis_storage.start_analysis(session_id)

        analysis_storage.save_analysis(
            create_record(
                session_id,
                model=model,
            )
        )

    record = analysis_storage.get_analysis(
        session_id
    )

    assert record.model == "model-2"


def test_get_specific_version(
    analysis_storage,
    session_id,
):
    for model in ["model-1", "model-2"]:
        analysis_storage.start_analysis(session_id)

        analysis_storage.save_analysis(
            create_record(
                session_id,
                model=model,
            )
        )

    record = analysis_storage.get_analysis(
        session_id,
        version=1,
    )

    assert record.model == "model-1"


def test_fail_analysis(
    analysis_storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    metadata = analysis_storage.fail_analysis(
        session_id,
        error_type="server_unavailable",
        message="503 UNAVAILABLE",
        retryable=True,
    )

    assert metadata["analysis_status"] == "failed"
    assert metadata["analysis_failed_at"] is not None

    assert metadata["analysis_error"] == {
        "type": "server_unavailable",
        "message": "503 UNAVAILABLE",
        "retryable": True,
    }


def test_fail_without_start(
    analysis_storage,
    session_id,
):
    with pytest.raises(
        ValueError,
        match="not been started",
    ):
        analysis_storage.fail_analysis(
            session_id,
            error_type="test",
            message="Test error",
        )


def test_retry_failed_analysis(
    analysis_storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    analysis_storage.fail_analysis(
        session_id,
        error_type="server_unavailable",
        message="503 UNAVAILABLE",
        retryable=True,
    )

    metadata = analysis_storage.start_analysis(
        session_id
    )

    assert metadata["analysis_status"] == "processing"
    assert metadata["analysis_attempts"] == 2
    assert metadata["analysis_error"] is None


def test_successful_retry(
    analysis_storage,
    storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    analysis_storage.fail_analysis(
        session_id,
        error_type="server_unavailable",
        message="503 UNAVAILABLE",
        retryable=True,
    )

    analysis_storage.start_analysis(session_id)

    version = analysis_storage.save_analysis(
        create_record(session_id)
    )

    metadata = storage.get_metadata(session_id)

    assert version == 1
    assert metadata["analysis_attempts"] == 2
    assert metadata["analysis_status"] == "completed"
    assert metadata["analysis_error"] is None


def test_failed_reanalysis_preserves_previous_result(
    analysis_storage,
    storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    original = create_record(
        session_id,
        model="model-1",
    )

    analysis_storage.save_analysis(original)

    analysis_storage.start_analysis(session_id)

    analysis_storage.fail_analysis(
        session_id,
        error_type="server_unavailable",
        message="503 UNAVAILABLE",
        retryable=True,
    )

    metadata = storage.get_metadata(session_id)

    assert metadata["analysis_status"] == "failed"
    assert metadata["analysis_version"] == 1

    assert analysis_storage.get_analysis(
        session_id
    ) == original


def test_analysis_history(
    analysis_storage,
    session_id,
):
    for version in ["1.0", "2.0"]:
        analysis_storage.start_analysis(session_id)

        analysis_storage.save_analysis(
            create_record(
                session_id,
                prompt_version=version,
            )
        )

    history = analysis_storage.get_analysis_history(
        session_id
    )

    assert len(history) == 2

    assert history[0]["version"] == 1
    assert history[0]["prompt_version"] == "1.0"

    assert history[1]["version"] == 2
    assert history[1]["prompt_version"] == "2.0"


def test_empty_analysis_history(
    analysis_storage,
    session_id,
):
    assert analysis_storage.get_analysis_history(
        session_id
    ) == []


def test_audio_analysis_metadata(
    analysis_storage,
    storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    analysis_storage.save_analysis(
        create_record(
            session_id,
            audio_analyzed=True,
        )
    )

    metadata = storage.get_metadata(session_id)

    assert metadata["analysis_audio_analyzed"] is True


def test_storage_survives_new_instance(
    analysis_storage,
    storage,
    session_id,
):
    analysis_storage.start_analysis(session_id)

    record = create_record(session_id)

    analysis_storage.save_analysis(record)

    new_storage = SessionStorage(
        storage.base_dir
    )

    new_analysis_storage = AnalysisStorage(
        new_storage
    )

    loaded = new_analysis_storage.get_analysis(
        session_id
    )

    assert loaded == record
    
def test_save_and_load_learning_data(
    analysis_storage,
    session_id,
):
    from backend.models.learning_attempt import LearningData

    analysis_storage.start_analysis(session_id)

    record = create_record(session_id)

    record.schema_version = "1.2"

    record.learning_data = LearningData(
        version="1.1",
        warnings=["Test learning warning"],
    )

    version = analysis_storage.save_analysis(
        record
    )

    loaded = analysis_storage.get_analysis(
        session_id,
        version,
    )

    assert loaded.schema_version == "1.2"
    assert loaded.learning_data is not None
    assert loaded.learning_data.version == "1.1"

    assert loaded.learning_data.warnings == [
        "Test learning warning"
    ]

    assert loaded.learning_data == record.learning_data


def test_legacy_record_without_learning_data(
    session_id,
):
    from backend.models.analysis import AnalysisRecord

    record = create_record(session_id)

    data = record.model_dump(mode="json")

    data.pop("learning_data", None)

    loaded = AnalysisRecord.model_validate(data)

    assert loaded.learning_data is None
    assert loaded.schema_version == record.schema_version