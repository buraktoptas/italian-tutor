from dataclasses import dataclass
from enum import Enum


class LocationStatus(str, Enum):
    UNIQUE = "unique"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class EvidenceLocation:
    quote_start: int
    quote_end: int
    expression_start: int
    expression_end: int


@dataclass(frozen=True)
class LocationResult:
    candidates: tuple[EvidenceLocation, ...]

    @property
    def status(self):
        if not self.candidates:
            return LocationStatus.NOT_FOUND

        if len(self.candidates) == 1:
            return LocationStatus.UNIQUE

        return LocationStatus.AMBIGUOUS

    @property
    def location(self):
        if self.status == LocationStatus.UNIQUE:
            return self.candidates[0]

        return None


class EvidenceLocator:
    @staticmethod
    def find_occurrences(text, expression):
        if not expression.strip():
            return []

        positions = []

        start = text.find(expression)

        while start != -1:
            positions.append(start)

            start = text.find(
                expression,
                start + 1,
            )

        return positions

    def locate(
        self,
        text,
        quote,
        expression,
        quote_start=None,
        expression_start=None,
    ):
        if (
            not text.strip()
            or not quote.strip()
            or not expression.strip()
        ):
            return LocationResult(())

        if expression not in quote:
            return LocationResult(())

        quote_positions = self.find_occurrences(
            text,
            quote,
        )

        if quote_start is not None:
            quote_positions = [
                position
                for position in quote_positions
                if position == quote_start
            ]

        relative_positions = self.find_occurrences(
            quote,
            expression,
        )

        candidates = []

        for position in quote_positions:
            quote_end = position + len(quote)

            for relative_position in relative_positions:
                absolute_start = (
                    position + relative_position
                )

                absolute_end = (
                    absolute_start + len(expression)
                )

                if (
                    expression_start is not None
                    and absolute_start != expression_start
                ):
                    continue

                candidates.append(
                    EvidenceLocation(
                        quote_start=position,
                        quote_end=quote_end,
                        expression_start=absolute_start,
                        expression_end=absolute_end,
                    )
                )

        return LocationResult(
            candidates=tuple(
                dict.fromkeys(candidates)
            )
        )


evidence_locator = EvidenceLocator()