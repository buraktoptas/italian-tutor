from enum import Enum

from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
)


class ReviewRating(str, Enum):
    AGAIN = "again"
    HARD = "hard"
    GOOD = "good"
    EASY = "easy"


class VocabularyReviewEvent(BaseModel):
    review_id: str

    rating: ReviewRating

    reviewed_at: AwareDatetime

    due_at: AwareDatetime

    interval_seconds: int = Field(gt=0)


class VocabularyStudyState(BaseModel):
    version: str = "1.0"

    card_id: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    expression: str

    meanings_tr: list[str] = Field(
        default_factory=list,
    )

    reviews: list[VocabularyReviewEvent] = Field(
        default_factory=list,
    )

    @property
    def review_count(self):
        return len(self.reviews)

    @property
    def lapse_count(self):
        return sum(
            review.rating == ReviewRating.AGAIN
            for review in self.reviews
        )

    @property
    def latest_review(self):
        if not self.reviews:
            return None

        return self.reviews[-1]

    @property
    def due_at(self):
        latest = self.latest_review

        return (
            latest.due_at
            if latest is not None
            else None
        )

    @property
    def interval_seconds(self):
        latest = self.latest_review

        return (
            latest.interval_seconds
            if latest is not None
            else 0
        )