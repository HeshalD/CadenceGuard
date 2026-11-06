import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    # Capped so nobody can make the server hash megabytes of input.
    password: str = Field(min_length=1, max_length=256)
    # Which sign-in page the request came from. When given, the account's role must match it exactly.
    portal: Literal["viewer", "operator", "admin"] | None = None
    # "mobile" (the app): no cookie; the refresh token is returned in the response body, to be kept in the
    # phone's secure storage. Any role may sign in on a phone unless `portal` is also given.
    client: Literal["web", "mobile"] = "web"
    device_name: str | None = Field(default=None, max_length=100)

    @field_validator("email")
    @classmethod
    def _looks_like_an_email(cls, v: str) -> str:
        v = v.strip()
        if "@" not in v or v.startswith("@") or v.endswith("@"):
            raise ValueError("not a valid email address")
        return v


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None


class SessionOut(BaseModel):
    """Returned to a browser by sign-in and refresh. The refresh token travels only in an httpOnly cookie and
    these responses never mention it, so page scripts cannot see it."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class MobileSessionOut(SessionOut):
    """Returned to the mobile app (`client: "mobile"`): the refresh token is in the body, to be kept in the
    phone's secure storage."""

    refresh_token: str
    refresh_expires_in: int  # seconds a mobile refresh token stays valid if unused


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class LogoutIn(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=20, max_length=200)
    # This phone's push token: signing out also stops alerts going to it.
    push_token: str | None = Field(default=None, min_length=10, max_length=300)


class DeviceSession(BaseModel):
    id: uuid.UUID
    client: Literal["web", "mobile"]
    device_name: str | None
    user_agent: str | None
    started_at: datetime
    last_used_at: datetime
    current: bool


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)
