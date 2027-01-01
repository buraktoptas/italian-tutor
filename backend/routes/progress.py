from fastapi import APIRouter

from ..services.progress_dashboard import progress_dashboard


router = APIRouter(
    prefix="/api/progress",
    tags=["progress"],
)


@router.get("")
def get_progress():
    return progress_dashboard.build_dashboard()