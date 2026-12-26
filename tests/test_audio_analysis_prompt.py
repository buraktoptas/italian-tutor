from backend.prompts.analysis import (
    ANALYSIS_PROMPT,
    ANALYSIS_PROMPT_VERSION,
)

from backend.prompts.audio_analysis import (
    AUDIO_ANALYSIS_PROMPT,
    AUDIO_ANALYSIS_PROMPT_VERSION,
    get_analysis_prompt,
    get_analysis_prompt_version,
)


def test_audio_prompt_exists():
    assert AUDIO_ANALYSIS_PROMPT.strip()


def test_audio_prompt_version_exists():
    assert AUDIO_ANALYSIS_PROMPT_VERSION == "1.1"


def test_transcript_only_prompt():
    assert get_analysis_prompt(False) == ANALYSIS_PROMPT


def test_default_prompt_is_transcript_only():
    assert get_analysis_prompt() == ANALYSIS_PROMPT


def test_multimodal_prompt_contains_base_prompt():
    prompt = get_analysis_prompt(True)

    assert prompt.startswith(ANALYSIS_PROMPT)


def test_multimodal_prompt_contains_audio_prompt():
    prompt = get_analysis_prompt(True)

    assert AUDIO_ANALYSIS_PROMPT in prompt


def test_transcript_only_prompt_version():
    assert (
        get_analysis_prompt_version(False)
        == ANALYSIS_PROMPT_VERSION
    )


def test_multimodal_prompt_version():
    assert get_analysis_prompt_version(True) == (
        f"{ANALYSIS_PROMPT_VERSION}"
        f"+audio-{AUDIO_ANALYSIS_PROMPT_VERSION}"
    )


def test_pronunciation_requires_audio_evidence():
    assert (
        "Never use transcript-only evidence for pronunciation."
        in AUDIO_ANALYSIS_PROMPT
    )


def test_uncertain_pronunciation_excluded():
    assert (
        "below 0.75"
        in AUDIO_ANALYSIS_PROMPT
    )


def test_regional_pronunciation_protected():
    assert (
        "Do not classify acceptable regional pronunciation"
        in AUDIO_ANALYSIS_PROMPT
    )


def test_transcription_errors_considered():
    assert (
        "possible_transcription_error"
        in AUDIO_ANALYSIS_PROMPT
    )


def test_local_metrics_preserved():
    assert (
        "Do not recalculate or replace these values."
        in AUDIO_ANALYSIS_PROMPT
    )


def test_timestamps_not_invented():
    assert (
        "Do not invent precise timestamps."
        in AUDIO_ANALYSIS_PROMPT
    )


def test_tutor_speech_excluded():
    assert (
        "Never evaluate the tutor's language"
        in AUDIO_ANALYSIS_PROMPT
    )


def test_original_transcript_preserved():
    assert (
        "Keep the original field of corrected_messages exactly"
        in AUDIO_ANALYSIS_PROMPT
    )


def test_cefr_not_based_on_speech_speed():
    assert (
        "Do not infer CEFR level directly from words per minute."
        in AUDIO_ANALYSIS_PROMPT
    )


def test_hesitation_not_inferred_from_silence():
    assert (
        "Do not infer hesitation duration from total non-speech"
        in AUDIO_ANALYSIS_PROMPT
    )
    
def test_specific_weaknesses_require_evidence():
    assert (
        "Every specific pronunciation weakness"
        in AUDIO_ANALYSIS_PROMPT
    )


def test_pronunciation_not_inferred_from_spelling():
    assert (
        "Do not use written spelling as evidence"
        in AUDIO_ANALYSIS_PROMPT
    )


def test_pronunciation_errors_not_invented_for_score():
    assert (
        "Do not invent pronunciation mistakes merely to justify"
        in AUDIO_ANALYSIS_PROMPT
    )


def test_correct_pronunciation_observations():
    assert (
        "Recognize specific correct pronunciation examples"
        in AUDIO_ANALYSIS_PROMPT
    )


def test_practice_examples_not_evidence():
    assert (
        "Practice examples do not constitute evidence of mistakes."
        in AUDIO_ANALYSIS_PROMPT
    )


def test_pronunciation_priorities_require_evidence():
    assert (
        "Pronunciation learning priorities are evidence-based."
        in AUDIO_ANALYSIS_PROMPT
    )


def test_borrowed_word_pronunciation():
    assert (
        "Do not infer Italian consonant length from the spelling"
        in AUDIO_ANALYSIS_PROMPT
    )