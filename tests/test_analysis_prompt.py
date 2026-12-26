from backend.prompts.analysis import (
    ANALYSIS_PROMPT,
    ANALYSIS_PROMPT_VERSION,
)
from backend.prompts.audio_analysis import (
    get_analysis_prompt,
    get_analysis_prompt_version,
)


def test_analysis_prompt_version():
    assert ANALYSIS_PROMPT_VERSION == "1.3"


def test_minimal_correction_required():
    assert (
        "The corrected version is a minimal correction"
        in ANALYSIS_PROMPT
    )


def test_tense_and_modality_preserved():
    assert (
        "Preserve the distinction between present, past, future"
        in ANALYSIS_PROMPT
    )


def test_correct_sentences_preserved():
    assert (
        "If the original sentence is correct"
        in ANALYSIS_PROMPT
    )


def test_error_coverage_independent_of_priorities():
    assert (
        "The limit on learning_priorities must never limit"
        in ANALYSIS_PROMPT
    )


def test_corrections_checked_against_mistakes():
    assert (
        "Every substantive linguistic correction"
        in ANALYSIS_PROMPT
    )


def test_optional_improvements_not_counted_as_errors():
    assert (
        "Optional stylistic improvements must not be counted"
        in ANALYSIS_PROMPT
    )


def test_orthographic_artifacts_excluded():
    assert (
        "Purely orthographic artifacts should normally be omitted"
        in ANALYSIS_PROMPT
    )


def test_uncertain_transcription_not_confirmed_error():
    assert (
        "Do not count it as a confirmed incorrect use."
        in ANALYSIS_PROMPT
    )


def test_self_correction_recognized():
    assert (
        "When the student successfully corrects an initial fragment"
        in ANALYSIS_PROMPT
    )


def test_vocabulary_learning_purpose():
    assert (
        "Use reason_tr to explain the learning purpose"
        in ANALYSIS_PROMPT
    )


def test_unknown_vocabulary_not_assumed():
    assert (
        "An expression not observed in the conversation"
        in ANALYSIS_PROMPT
    )


def test_instructional_examples_not_observations():
    assert (
        "These examples are instructional only."
        in ANALYSIS_PROMPT
    )


def test_final_educational_quality_check():
    assert (
        "FINAL EDUCATIONAL QUALITY CHECK"
        in ANALYSIS_PROMPT
    )


def test_updated_multimodal_prompt_version():
    assert get_analysis_prompt_version(True) == (
        "1.3+audio-1.1"
    )


def test_updated_rules_in_multimodal_prompt():
    assert (
        "TRANSCRIPTION ARTIFACTS AND UNCERTAIN EVIDENCE"
        in get_analysis_prompt(True)
    )