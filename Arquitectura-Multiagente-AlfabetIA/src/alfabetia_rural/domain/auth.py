from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from pydantic import Field

from alfabetia_rural.domain.enums import UserRole
from alfabetia_rural.domain.models import StrictBaseModel, utcnow


class UserRecord(StrictBaseModel):
    """Entidad interna de usuario con hash de contraseña (nunca exponer directamente en HTTP)."""

    user_id: str = Field(default_factory=lambda: str(uuid4()))
    username: str = Field(min_length=3, max_length=128)
    password_hash: str
    role: UserRole
    participant_pid: str | None = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=utcnow)


class AuthenticatedUser(StrictBaseModel):
    """Representación pública segura del usuario autenticado."""

    user_id: str
    username: str
    role: UserRole
    participant_pid: str | None = None
    is_active: bool = True
    created_at: datetime

    @classmethod
    def from_record(cls, record: UserRecord) -> AuthenticatedUser:
        return cls(
            user_id=record.user_id,
            username=record.username,
            role=record.role,
            participant_pid=record.participant_pid,
            is_active=record.is_active,
            created_at=record.created_at,
        )


class RefreshTokenRecord(StrictBaseModel):
    """Registro persistido de refresh token (almacena únicamente el hash SHA-256)."""

    token_id: str
    user_id: str
    token_hash: str
    expires_at: datetime
    revoked_at: datetime | None = None
    replaced_by: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class LoginAttemptRecord(StrictBaseModel):
    """Seguimiento de intentos fallidos de inicio de sesión para bloqueo temporal."""

    key: str
    failed_count: int = Field(default=0, ge=0)
    first_failed_at: datetime = Field(default_factory=utcnow)
    locked_until: datetime | None = None
