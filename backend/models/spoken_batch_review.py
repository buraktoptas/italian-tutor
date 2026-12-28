from pydantic import BaseModel, Field

from .spoken_review import (
    SpokenReviewResult,
)


class SpokenBatchReviewItem(BaseModel):
    attempt_id: str = Field(
        min_length=1,
    )

    result: SpokenReviewResult


class SpokenBatchReviewResult(BaseModel):
    items: list[
        SpokenBatchReviewItem
    ] = Field(
        min_length=2,
        max_length=5,
    )


class SpokenBatchReviewRecord(BaseModel):
    batch_id: str

    schema_version: str = "1.0"

    prompt_version: str

    created_at: str

    model: str

    result: SpokenBatchReviewResult

    usage: dict = Field(
        default_factory=dict,
    )