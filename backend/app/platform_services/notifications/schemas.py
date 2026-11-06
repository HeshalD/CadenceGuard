import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class NotificationAlert(BaseModel):
    id: uuid.UUID
    title: str
    message: str
    severity: str
    status: str
    pump_name: str | None


class NotificationOut(BaseModel):
    id: uuid.UUID
    event: str  # opened | resolved
    created_at: datetime
    read_at: datetime | None
    alert: NotificationAlert


class UnreadCount(BaseModel):
    unread: int


class MarkRead(BaseModel):
    """Mark some notifications read, or all of the caller's (`all`)."""

    ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)
    all: bool = False


class DeviceIn(BaseModel):
    # Expo push tokens look like ExponentPushToken[xxxxxxxx].
    token: str = Field(min_length=10, max_length=300, pattern=r"^(Expo|Exponent)PushToken\[[^\]\s]+\]$")
    platform: Literal["ios", "android"]


class DeviceRemove(BaseModel):
    token: str = Field(min_length=10, max_length=300)
