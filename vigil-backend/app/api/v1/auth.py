from fastapi import APIRouter, Depends

from app.core.auth import ReviewerContext, get_current_reviewer

router = APIRouter(tags=["Authentication"])


@router.get("/me")
def get_current_user(reviewer: ReviewerContext = Depends(get_current_reviewer)) -> dict[str, str | None]:
    """Return the signed-in reviewer."""
    return {
        "username": reviewer.login,
        "name": reviewer.login,
        "email": reviewer.login if "@" in reviewer.login else None,
    }
