from fastapi import APIRouter

from ..services.daily_plan import daily_plan


router = APIRouter(
    prefix="/api/daily-plan",
    tags=["daily-plan"],
)


@router.get("")
def get_daily_plan():
    return daily_plan.build_plan()