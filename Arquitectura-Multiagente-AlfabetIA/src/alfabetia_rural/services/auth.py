from __future__ import annotations

import hashlib
import hmac
import logging
import math
import secrets
from datetime import timedelta
from typing import Any
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from alfabetia_rural.config import Settings
from alfabetia_rural.domain.auth import (
    AuthenticatedUser,
    LoginAttemptRecord,
    RefreshTokenRecord,
    UserRecord,
)
from alfabetia_rural.domain.enums import MemoryLayer, UserRole
from alfabetia_rural.domain.models import AuditRecord, utcnow
from alfabetia_rural.storage.sqlite_store import SQLiteStore

logger = logging.getLogger("alfabetia_rural.auth")

MIN_PASSWORD_LENGTH = 8
MIN_PRODUCTION_JWT_SECRET_LENGTH = 32

_PASSWORD_HASHER = PasswordHasher()
# Hash dummy calculado al cargar el módulo para igualar tiempos ante usuarios inexistentes
_DUMMY_PASSWORD_HASH = _PASSWORD_HASHER.hash("alfabetia-dummy-timing-guard")


class AuthError(Exception):
    """Excepción base de autenticación traducible a HTTPException."""

    def __init__(
        self,
        detail: str,
        *,
        status_code: int = 401,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.headers = headers or {}


class InvalidCredentialsError(AuthError):
    def __init__(self, detail: str = "Credenciales inválidas.") -> None:
        super().__init__(detail, status_code=401, headers={"WWW-Authenticate": "Bearer"})


class InvalidTokenError(AuthError):
    def __init__(self, detail: str = "Token inválido o expirado.") -> None:
        super().__init__(detail, status_code=401, headers={"WWW-Authenticate": "Bearer"})


class AccountLockedError(AuthError):
    def __init__(self, retry_after_seconds: int) -> None:
        seconds = max(1, int(retry_after_seconds))
        super().__init__(
            "Cuenta bloqueada temporalmente por demasiados intentos fallidos.",
            status_code=429,
            headers={"Retry-After": str(seconds)},
        )


def hash_password(password: str) -> str:
    """Genera un hash Argon2id con sal aleatoria."""
    return str(_PASSWORD_HASHER.hash(password))


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica una contraseña contra su hash Argon2id sin filtrar excepciones."""
    try:
        return bool(_PASSWORD_HASHER.verify(stored_hash, password))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class AuthService:
    """Servicio de identidad, hashing Argon2id, JWT (access + refresh revocable) y lockout."""

    def __init__(self, store: SQLiteStore, settings: Settings) -> None:
        self.store = store
        self.settings = settings
        self.algorithm = settings.jwt_algorithm
        self.secret = self._resolve_jwt_secret(settings)

    @staticmethod
    def _resolve_jwt_secret(settings: Settings) -> str:
        secret = (settings.jwt_secret or "").strip()
        is_prod = settings.env.strip().lower() == "production"
        if is_prod:
            if len(secret) < MIN_PRODUCTION_JWT_SECRET_LENGTH:
                raise RuntimeError(
                    "ALFABETIA_JWT_SECRET es obligatorio y debe tener al menos "
                    f"{MIN_PRODUCTION_JWT_SECRET_LENGTH} caracteres cuando ALFABETIA_ENV=production."
                )
            return secret
        if secret:
            return secret
        logger.warning(
            "ALFABETIA_JWT_SECRET no configurado en entorno '%s'; usando secreto efímero en memoria.",
            settings.env,
        )
        return secrets.token_urlsafe(48)

    def create_user(
        self,
        *,
        username: str,
        password: str,
        role: UserRole,
        participant_pid: str | None = None,
        is_active: bool = True,
    ) -> AuthenticatedUser:
        clean_username = username.strip().lower()
        if len(clean_username) < 3:
            raise ValueError("El nombre de usuario debe tener al menos 3 caracteres.")
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValueError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
        clean_pid = participant_pid.strip() if participant_pid else None
        if role == UserRole.participant and not clean_pid:
            raise ValueError("participant_pid es obligatorio para usuarios con rol 'participant'.")

        record = UserRecord(
            username=clean_username,
            password_hash=hash_password(password),
            role=role,
            participant_pid=clean_pid,
            is_active=is_active,
        )
        created = self.store.create_user(record)
        self.store.append_audit(
            AuditRecord(
                agent="AUTH",
                pid=created.participant_pid,
                action="user_created",
                memory_layer=MemoryLayer.policy,
                payload={
                    "user_id": created.user_id,
                    "username": created.username,
                    "role": created.role.value,
                    "is_active": created.is_active,
                },
            )
        )
        return AuthenticatedUser.from_record(created)

    def authenticate(self, username: str, password: str) -> tuple[str, str, int, AuthenticatedUser]:
        normalized = username.strip().lower()
        attempt_key = f"user:{normalized}"
        now = utcnow()

        attempt = self.store.get_login_attempt(attempt_key)
        if attempt and attempt.locked_until and attempt.locked_until > now:
            retry_after = math.ceil((attempt.locked_until - now).total_seconds())
            self.store.append_audit(
                AuditRecord(
                    agent="AUTH",
                    action="login_locked",
                    memory_layer=MemoryLayer.policy,
                    payload={"username": normalized, "retry_after_seconds": retry_after},
                )
            )
            raise AccountLockedError(retry_after_seconds=retry_after)

        user = self.store.get_user_by_username(normalized)
        if user is None:
            # Ejecutar verificación ficticia para mitigar enumeración por tiempo de respuesta
            verify_password(password, _DUMMY_PASSWORD_HASH)
            self._record_failed_login(attempt_key, normalized, attempt, now)
            raise InvalidCredentialsError()

        password_ok = verify_password(password, user.password_hash)
        if not password_ok or not user.is_active:
            self._record_failed_login(attempt_key, normalized, attempt, now)
            raise InvalidCredentialsError()

        self.store.clear_login_attempt(attempt_key)
        access_token, refresh_token, expires_in, _ = self._issue_token_pair(user)
        self.store.append_audit(
            AuditRecord(
                agent="AUTH",
                pid=user.participant_pid,
                action="login_success",
                memory_layer=MemoryLayer.policy,
                payload={
                    "user_id": user.user_id,
                    "username": user.username,
                    "role": user.role.value,
                },
            )
        )
        return access_token, refresh_token, expires_in, AuthenticatedUser.from_record(user)

    def _record_failed_login(
        self,
        attempt_key: str,
        username: str,
        previous: LoginAttemptRecord | None,
        now: Any,
    ) -> None:
        window = timedelta(minutes=self.settings.login_window_minutes)
        if previous is None or (now - previous.first_failed_at) > window or (
            previous.locked_until is not None and previous.locked_until <= now
        ):
            failed_count = 1
            first_failed_at = now
        else:
            failed_count = previous.failed_count + 1
            first_failed_at = previous.first_failed_at

        locked_until = None
        if failed_count >= self.settings.login_max_attempts:
            locked_until = now + timedelta(minutes=self.settings.login_lockout_minutes)

        self.store.upsert_login_attempt(
            LoginAttemptRecord(
                key=attempt_key,
                failed_count=failed_count,
                first_failed_at=first_failed_at,
                locked_until=locked_until,
            )
        )
        self.store.append_audit(
            AuditRecord(
                agent="AUTH",
                action="login_failed",
                memory_layer=MemoryLayer.policy,
                payload={
                    "username": username,
                    "failed_count": failed_count,
                    "locked": locked_until is not None,
                },
            )
        )

    def _issue_token_pair(self, user: UserRecord) -> tuple[str, str, int, str]:
        now = utcnow()
        access_ttl = timedelta(minutes=self.settings.access_token_ttl_minutes)
        refresh_ttl = timedelta(days=self.settings.refresh_token_ttl_days)
        access_exp = now + access_ttl
        refresh_exp = now + refresh_ttl

        access_payload = {
            "sub": user.user_id,
            "username": user.username,
            "role": user.role.value,
            "pid": user.participant_pid,
            "type": "access",
            "jti": str(uuid4()),
            "iat": int(now.timestamp()),
            "exp": int(access_exp.timestamp()),
        }
        refresh_jti = str(uuid4())
        refresh_payload = {
            "sub": user.user_id,
            "type": "refresh",
            "jti": refresh_jti,
            "iat": int(now.timestamp()),
            "exp": int(refresh_exp.timestamp()),
        }

        access_token = jwt.encode(access_payload, self.secret, algorithm=self.algorithm)
        refresh_token = jwt.encode(refresh_payload, self.secret, algorithm=self.algorithm)

        self.store.save_refresh_token(
            RefreshTokenRecord(
                token_id=refresh_jti,
                user_id=user.user_id,
                token_hash=_hash_token(refresh_token),
                expires_at=refresh_exp,
                created_at=now,
            )
        )
        return access_token, refresh_token, int(access_ttl.total_seconds()), refresh_jti

    def _decode_jwt(self, token: str, *, expected_type: str) -> dict[str, Any]:
        try:
            payload = jwt.decode(token, self.secret, algorithms=[self.algorithm])
        except jwt.ExpiredSignatureError as exc:
            raise InvalidTokenError("Token expirado.") from exc
        except jwt.InvalidTokenError as exc:
            raise InvalidTokenError("Token inválido.") from exc

        if not isinstance(payload, dict) or payload.get("type") != expected_type:
            raise InvalidTokenError("Tipo de token inválido.")
        return payload

    def verify_access_token(self, token: str) -> AuthenticatedUser:
        payload = self._decode_jwt(token, expected_type="access")
        user_id = payload.get("sub")
        if not isinstance(user_id, str) or not user_id:
            raise InvalidTokenError("Token sin sujeto válido.")
        user = self.store.get_user_by_id(user_id)
        if user is None or not user.is_active:
            raise InvalidTokenError("Usuario inactivo o inexistente.")
        return AuthenticatedUser.from_record(user)

    def refresh_session(self, raw_refresh_token: str) -> tuple[str, str, int, AuthenticatedUser]:
        payload = self._decode_jwt(raw_refresh_token, expected_type="refresh")
        token_id = payload.get("jti")
        user_id = payload.get("sub")
        if not isinstance(token_id, str) or not isinstance(user_id, str):
            raise InvalidTokenError("Token de refresco mal formado.")

        stored = self.store.get_refresh_token(token_id)
        if stored is None or stored.user_id != user_id:
            raise InvalidTokenError("Token de refresco no reconocido.")

        if not hmac.compare_digest(stored.token_hash, _hash_token(raw_refresh_token)):
            raise InvalidTokenError("Token de refresco inválido.")

        if stored.revoked_at is not None:
            # Detección de reutilización de refresh token: revocar todas las sesiones del usuario
            revoked = self.store.revoke_all_user_refresh_tokens(user_id)
            self.store.append_audit(
                AuditRecord(
                    agent="AUTH",
                    action="token_reuse_detected",
                    memory_layer=MemoryLayer.policy,
                    payload={"user_id": user_id, "token_id": token_id, "revoked_tokens": revoked},
                )
            )
            raise InvalidTokenError("Token de refresco revocado o reutilizado.")

        if stored.expires_at <= utcnow():
            raise InvalidTokenError("Token de refresco expirado.")

        user = self.store.get_user_by_id(user_id)
        if user is None or not user.is_active:
            raise InvalidTokenError("Usuario inactivo o inexistente.")

        access_token, new_refresh_token, expires_in, new_jti = self._issue_token_pair(user)
        self.store.revoke_refresh_token(token_id, replaced_by=new_jti)
        self.store.append_audit(
            AuditRecord(
                agent="AUTH",
                pid=user.participant_pid,
                action="token_refresh",
                memory_layer=MemoryLayer.policy,
                payload={"user_id": user.user_id, "old_token_id": token_id, "new_token_id": new_jti},
            )
        )
        return access_token, new_refresh_token, expires_in, AuthenticatedUser.from_record(user)

    def logout(
        self,
        user: AuthenticatedUser,
        *,
        raw_refresh_token: str | None = None,
        revoke_all: bool = False,
    ) -> int:
        if revoke_all or raw_refresh_token is None:
            revoked_count = self.store.revoke_all_user_refresh_tokens(user.user_id)
        else:
            payload = self._decode_jwt(raw_refresh_token, expected_type="refresh")
            if payload.get("sub") != user.user_id:
                raise InvalidTokenError("El token de refresco no pertenece al usuario autenticado.")
            token_id = payload.get("jti")
            if not isinstance(token_id, str):
                raise InvalidTokenError("Token de refresco mal formado.")
            revoked_count = 1 if self.store.revoke_refresh_token(token_id) else 0

        self.store.append_audit(
            AuditRecord(
                agent="AUTH",
                pid=user.participant_pid,
                action="logout",
                memory_layer=MemoryLayer.policy,
                payload={
                    "user_id": user.user_id,
                    "revoke_all": revoke_all or raw_refresh_token is None,
                    "revoked_tokens": revoked_count,
                },
            )
        )
        return revoked_count
