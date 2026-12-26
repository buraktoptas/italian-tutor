import pytest

from backend.services.evidence_locator import (
    EvidenceLocator,
    EvidenceLocation,
    LocationStatus,
)


@pytest.fixture
def locator():
    return EvidenceLocator()


def test_single_occurrence(locator):
    assert locator.find_occurrences(
        "Ieri ho andato al lavoro.",
        "ho andato",
    ) == [5]


def test_multiple_occurrences(locator):
    assert locator.find_occurrences(
        "ciao ciao ciao",
        "ciao",
    ) == [0, 5, 10]


def test_overlapping_occurrences(locator):
    assert locator.find_occurrences(
        "aaaa",
        "aa",
    ) == [0, 1, 2]


def test_missing_occurrence(locator):
    assert locator.find_occurrences(
        "Sono andato",
        "ho andato",
    ) == []


@pytest.mark.parametrize(
    "expression",
    ["", " ", "\n"],
)
def test_empty_expression(locator, expression):
    assert locator.find_occurrences(
        "Ciao",
        expression,
    ) == []


def test_unique_location(locator):
    result = locator.locate(
        text="Ieri ho andato al lavoro.",
        quote="Ieri ho andato",
        expression="ho andato",
    )

    assert result.status == LocationStatus.UNIQUE

    assert result.location == EvidenceLocation(
        quote_start=0,
        quote_end=14,
        expression_start=5,
        expression_end=14,
    )


def test_location_preserves_original_text(locator):
    text = "Ieri ho andato al supermercato."

    result = locator.locate(
        text=text,
        quote="Ieri ho andato",
        expression="ho andato",
    )

    location = result.location

    assert text[
        location.expression_start:
        location.expression_end
    ] == "ho andato"


def test_quote_not_found(locator):
    result = locator.locate(
        text="Sono andato al lavoro.",
        quote="Ieri ho andato",
        expression="ho andato",
    )

    assert result.status == LocationStatus.NOT_FOUND
    assert result.location is None


def test_expression_not_in_quote(locator):
    result = locator.locate(
        text="Ieri sono andato a casa.",
        quote="Ieri sono andato",
        expression="a casa",
    )

    assert result.status == LocationStatus.NOT_FOUND


def test_repeated_quote(locator):
    result = locator.locate(
        text="ho andato, ho andato",
        quote="ho andato",
        expression="ho andato",
    )

    assert result.status == LocationStatus.AMBIGUOUS
    assert result.location is None
    assert len(result.candidates) == 2


def test_repeated_expression_inside_quote(locator):
    text = "Ho detto ciao e poi ciao."

    result = locator.locate(
        text=text,
        quote=text,
        expression="ciao",
    )

    assert result.status == LocationStatus.AMBIGUOUS
    assert len(result.candidates) == 2


def test_resolve_with_context(locator):
    text = (
        "Ieri ho andato a casa. "
        "Oggi ho andato al lavoro."
    )

    result = locator.locate(
        text=text,
        quote="Oggi ho andato al lavoro.",
        expression="ho andato",
    )

    assert result.status == LocationStatus.UNIQUE

    assert result.location.expression_start == (
        text.rfind("ho andato")
    )


def test_resolve_with_quote_start(locator):
    text = "ciao ciao"

    result = locator.locate(
        text=text,
        quote="ciao",
        expression="ciao",
        quote_start=5,
    )

    assert result.status == LocationStatus.UNIQUE
    assert result.location.expression_start == 5


def test_resolve_with_expression_start(locator):
    text = "ciao e ciao"

    result = locator.locate(
        text=text,
        quote=text,
        expression="ciao",
        expression_start=7,
    )

    assert result.status == LocationStatus.UNIQUE
    assert result.location.expression_start == 7


def test_resolve_with_both_positions(locator):
    text = "ciao a tutti, ciao a tutti"

    result = locator.locate(
        text=text,
        quote="ciao a tutti",
        expression="ciao",
        quote_start=14,
        expression_start=14,
    )

    assert result.status == LocationStatus.UNIQUE


@pytest.mark.parametrize(
    "position",
    [-1, 1, 100],
)
def test_invalid_quote_start(locator, position):
    result = locator.locate(
        text="ciao",
        quote="ciao",
        expression="ciao",
        quote_start=position,
    )

    assert result.status == LocationStatus.NOT_FOUND


def test_invalid_expression_start(locator):
    result = locator.locate(
        text="ciao ciao",
        quote="ciao",
        expression="ciao",
        expression_start=2,
    )

    assert result.status == LocationStatus.NOT_FOUND


@pytest.mark.parametrize(
    "text, quote, expression",
    [
        ("", "ciao", "ciao"),
        ("ciao", "", "ciao"),
        ("ciao", "ciao", ""),
        (" ", "ciao", "ciao"),
        ("ciao", " ", "ciao"),
        ("ciao", "ciao", " "),
    ],
)
def test_invalid_empty_input(
    locator,
    text,
    quote,
    expression,
):
    result = locator.locate(
        text=text,
        quote=quote,
        expression=expression,
    )

    assert result.status == LocationStatus.NOT_FOUND


def test_case_preserved(locator):
    result = locator.locate(
        text="Ciao",
        quote="ciao",
        expression="ciao",
    )

    assert result.status == LocationStatus.NOT_FOUND


def test_italian_accents(locator):
    text = "Non so perché è così."

    result = locator.locate(
        text=text,
        quote="perché è così",
        expression="è così",
    )

    location = result.location

    assert text[
        location.expression_start:
        location.expression_end
    ] == "è così"


def test_italian_apostrophe(locator):
    text = "Ho sviluppato un'app."

    result = locator.locate(
        text=text,
        quote="un'app",
        expression="un'app",
    )

    assert result.status == LocationStatus.UNIQUE


def test_unicode_positions(locator):
    text = "🇮🇹 Ciao, come stai?"

    result = locator.locate(
        text=text,
        quote="come stai",
        expression="stai",
    )

    location = result.location

    assert text[
        location.expression_start:
        location.expression_end
    ] == "stai"


def test_no_automatic_fuzzy_matching(locator):
    result = locator.locate(
        text="Ieri sono andato.",
        quote="Ieri ho andato",
        expression="ho andato",
    )

    assert result.status == LocationStatus.NOT_FOUND


def test_self_correction_locations(locator):
    text = (
        "Ieri ho andato... "
        "scusa, sono andato al lavoro."
    )

    mistake = locator.locate(
        text=text,
        quote="Ieri ho andato",
        expression="ho andato",
    )

    correction = locator.locate(
        text=text,
        quote="scusa, sono andato",
        expression="sono andato",
    )

    assert mistake.status == LocationStatus.UNIQUE
    assert correction.status == LocationStatus.UNIQUE

    assert (
        mistake.location.expression_end
        < correction.location.expression_start
    )


def test_independent_repeated_mistakes(locator):
    text = (
        "Ieri ho andato a casa. "
        "Poi ho andato al supermercato."
    )

    first = locator.locate(
        text=text,
        quote="Ieri ho andato a casa",
        expression="ho andato",
    )

    second = locator.locate(
        text=text,
        quote="Poi ho andato al supermercato",
        expression="ho andato",
    )

    assert first.status == LocationStatus.UNIQUE
    assert second.status == LocationStatus.UNIQUE

    assert (
        first.location.expression_start
        != second.location.expression_start
    )