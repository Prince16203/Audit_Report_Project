import uuid
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models import Membership, User


@dataclass
class CurrentUser:
    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    roles: dict[str, str]  # module -> role


def get_current_user(
    x_dev_user: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> CurrentUser:
    """TEMPORARY dev login: picks the user by email (header X-Dev-User, or the default
    from settings). Replaced by real JWT verification in the auth step."""
    if settings.auth_mode != "dev" or settings.environment == "production":
        raise HTTPException(status_code=501, detail="Real authentication is not implemented yet")
    email = x_dev_user or settings.dev_user_email
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        raise HTTPException(
            status_code=401,
            detail=f"Unknown dev user {email}. Run: python -m scripts.seed_demo",
        )
    memberships = db.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    return CurrentUser(user.id, user.org_id, user.email, {m.module: m.role for m in memberships})


def ensure_role(user: CurrentUser, module: str, allowed: set[str]) -> None:
    role = user.roles.get(module)
    if role is None:
        raise HTTPException(status_code=403, detail="No access to this module")
    if role not in allowed:
        raise HTTPException(status_code=403, detail=f"Role '{role}' cannot do this")