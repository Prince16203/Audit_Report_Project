from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.deps import CurrentUser, get_current_user

router = APIRouter(tags=["me"])


class MeOut(BaseModel):
    email: str
    roles: dict[str, str]  # module -> role


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser = Depends(get_current_user)):
    return MeOut(email=user.email, roles=user.roles)