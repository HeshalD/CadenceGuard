from typing import Literal

from pydantic import BaseModel, Field

Role = Literal["viewer", "operator", "admin"]


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=256)
    role: Role = "viewer"


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    role: Role | None = None
    is_active: bool | None = None


class PasswordSet(BaseModel):
    new_password: str = Field(min_length=1, max_length=256)
