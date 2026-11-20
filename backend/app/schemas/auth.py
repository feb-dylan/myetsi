"""Request/response bodies for /api/auth (Phase 7).

The schema only caps sizes; the exact username/password rules live in app.services.accounts
so each failure gets its own error code (and a Burmese message in the frontend).
"""

import uuid

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(max_length=64)
    password: str = Field(max_length=1024)
    display_name: str | None = Field(default=None, max_length=300)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(max_length=64)
    password: str = Field(max_length=1024)


class Account(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str | None
    role: str


class AuthResponse(BaseModel):
    user: Account
