from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from alfabetia_rural.api.app import app
from alfabetia_rural.bootstrap import build_auth_service, build_store
from alfabetia_rural.cli import app as cli_app
from alfabetia_rural.config import Settings
from alfabetia_rural.domain.auth import LoginAttemptRecord
from alfabetia_rural.domain.enums import UserRole
from alfabetia_rural.domain.models import utcnow
from alfabetia_rural.services.auth import AuthService, hash_password, verify_password

TEST_JWT_SECRET = "test-jwt-secret-key-with-at-least-32-chars-0123456789"


def test_password_hashing_uses_argon2id_salted_and_verifies() -> None:
    secret = "ClaveRuralSegura!2026"
    hash_1 = hash_password(secret)
    hash_2 = hash_password(secret)

    assert hash_1.startswith("$argon2id$")
    assert hash_2.startswith("$argon2id$")
    assert hash_1 != hash_2  # Sal aleatoria distinta en cada invocación
    assert secret not in hash_1
    assert verify_password(secret, hash_1) is True
    assert verify_password("ClaveIncorrecta!2026", hash_1) is False
    assert verify_password(secret, "hash-corrupto") is False


def test_create_user_validation_and_cli(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "auth_cli.db"
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(db_path))
    monkeypatch.setenv("ALFABETIA_JWT_SECRET", TEST_JWT_SECRET)

    store = build_store()
    auth = build_auth_service(store=store)

    # participant sin participant_pid debe fallar
    with pytest.raises(ValueError, match="participant_pid"):
        auth.create_user(username="campesino1", password="Password123!", role=UserRole.participant)

    # contraseña corta debe fallar
    with pytest.raises(ValueError, match="8 caracteres"):
        auth.create_user(username="facil1", password="short", role=UserRole.facilitator)

    # CLI create-user crea admin y no filtra password_hash
    runner = CliRunner()
    res = runner.invoke(
        cli_app,
        [
            "create-user",
            "--username",
            "AdminRural",
            "--role",
            "admin",
            "--password",
            "AdminSeguro123!",
        ],
    )
    assert res.exit_code == 0, res.output
    assert "adminrural" in res.output
    assert "password_hash" not in res.output
    assert "AdminSeguro123!" not in res.output

    # Duplicado en CLI falla con código != 0
    dup = runner.invoke(
        cli_app,
        [
            "create-user",
            "--username",
            "adminrural",
            "--role",
            "admin",
            "--password",
            "AdminSeguro123!",
        ],
    )
    assert dup.exit_code == 1

    # En SQLite se almacena hash Argon2id, nunca texto plano
    stored = store.get_user_by_username("adminrural")
    assert stored is not None
    assert stored.password_hash.startswith("$argon2id$")
    assert stored.password_hash != "AdminSeguro123!"


def test_production_requires_strong_jwt_secret(tmp_path: Path) -> None:
    store = build_store(Settings(db_path=tmp_path / "prod_auth.db"))

    with pytest.raises(RuntimeError, match="ALFABETIA_JWT_SECRET"):
        AuthService(store=store, settings=Settings(db_path=tmp_path / "prod_auth.db", env="production", jwt_secret=None))

    with pytest.raises(RuntimeError, match="ALFABETIA_JWT_SECRET"):
        AuthService(
            store=store,
            settings=Settings(db_path=tmp_path / "prod_auth.db", env="production", jwt_secret="demasiado-corto"),
        )

    ok_service = AuthService(
        store=store,
        settings=Settings(db_path=tmp_path / "prod_auth.db", env="production", jwt_secret=TEST_JWT_SECRET),
    )
    assert ok_service.secret == TEST_JWT_SECRET


def test_login_me_refresh_rotation_reuse_detection_and_logout(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "auth_flow.db"
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(db_path))
    monkeypatch.setenv("ALFABETIA_FORCE_STUB_LLM", "1")
    monkeypatch.setenv("ALFABETIA_JWT_SECRET", TEST_JWT_SECRET)

    raw_password = "FacilitadorSeguro!2026"

    with TestClient(app) as client:
        app.state.auth.create_user(
            username="facilitador1",
            password=raw_password,
            role=UserRole.facilitator,
        )

        # /me sin token -> 401 con WWW-Authenticate: Bearer
        unauth = client.get("/api/v1/auth/me")
        assert unauth.status_code == 401
        assert unauth.headers.get("WWW-Authenticate") == "Bearer"

        # Login exitoso
        login = client.post(
            "/api/v1/auth/login",
            json={"username": "facilitador1", "password": raw_password},
        )
        assert login.status_code == 200
        tokens_1 = login.json()
        assert tokens_1["token_type"] == "bearer"
        assert tokens_1["expires_in"] == 900
        assert tokens_1["user"]["username"] == "facilitador1"
        assert tokens_1["user"]["role"] == "facilitator"
        assert "password_hash" not in tokens_1["user"]

        # /me con access token válido
        me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tokens_1['access_token']}"},
        )
        assert me.status_code == 200
        assert me.json()["username"] == "facilitador1"

        # Refresh rota el refresh token
        refreshed = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens_1["refresh_token"]},
        )
        assert refreshed.status_code == 200
        tokens_2 = refreshed.json()
        assert tokens_2["refresh_token"] != tokens_1["refresh_token"]
        assert tokens_2["access_token"] != tokens_1["access_token"]

        # Reutilizar el refresh token antiguo -> 401 + revocación de toda la cadena del usuario
        reused = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens_1["refresh_token"]},
        )
        assert reused.status_code == 401

        # El refresh token nuevo también queda revocado tras la detección de reuso
        after_reuse = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens_2["refresh_token"]},
        )
        assert after_reuse.status_code == 401

        # Nuevo login y logout revocando su refresh token
        login_2 = client.post(
            "/api/v1/auth/login",
            json={"username": "facilitador1", "password": raw_password},
        )
        assert login_2.status_code == 200
        tokens_3 = login_2.json()

        logout = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {tokens_3['access_token']}"},
            json={"refresh_token": tokens_3["refresh_token"]},
        )
        assert logout.status_code == 200
        assert logout.json() == {"status": "ok", "revoked_tokens": 1}

        # Tras logout, el refresh token no vuelve a servir
        post_logout = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens_3["refresh_token"]},
        )
        assert post_logout.status_code == 401

        # Auditoría registró los eventos sin filtrar contraseña ni tokens
        audit_entries = app.state.store.list_audit()
        actions = {entry["action"] for entry in audit_entries}
        assert {"user_created", "login_success", "token_refresh", "token_reuse_detected", "logout"}.issubset(
            actions
        )
        serialized_audit = str(audit_entries)
        assert raw_password not in serialized_audit
        assert tokens_1["refresh_token"] not in serialized_audit
        assert tokens_3["access_token"] not in serialized_audit


def test_expired_and_wrong_type_tokens_are_rejected(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "auth_exp.db"
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(db_path))
    monkeypatch.setenv("ALFABETIA_FORCE_STUB_LLM", "1")
    monkeypatch.setenv("ALFABETIA_JWT_SECRET", TEST_JWT_SECRET)

    with TestClient(app) as client:
        user = app.state.auth.create_user(
            username="auditor1",
            password="AuditorSeguro!2026",
            role=UserRole.data_auditor,
        )
        login = client.post(
            "/api/v1/auth/login",
            json={"username": "auditor1", "password": "AuditorSeguro!2026"},
        ).json()

        # Usar refresh token como access token -> 401
        wrong_as_access = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {login['refresh_token']}"},
        )
        assert wrong_as_access.status_code == 401

        # Usar access token en /refresh -> 401
        wrong_as_refresh = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": login["access_token"]},
        )
        assert wrong_as_refresh.status_code == 401

        # Access token expirado -> 401
        past = utcnow() - timedelta(minutes=5)
        expired_access = jwt.encode(
            {
                "sub": user.user_id,
                "username": user.username,
                "role": user.role.value,
                "type": "access",
                "jti": str(uuid4()),
                "iat": int((past - timedelta(minutes=15)).timestamp()),
                "exp": int(past.timestamp()),
            },
            TEST_JWT_SECRET,
            algorithm="HS256",
        )
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_access}"}).status_code
            == 401
        )

        # Refresh token expirado -> 401
        expired_refresh = jwt.encode(
            {
                "sub": user.user_id,
                "type": "refresh",
                "jti": str(uuid4()),
                "iat": int((past - timedelta(days=7)).timestamp()),
                "exp": int(past.timestamp()),
            },
            TEST_JWT_SECRET,
            algorithm="HS256",
        )
        assert client.post("/api/v1/auth/refresh", json={"refresh_token": expired_refresh}).status_code == 401


def test_login_lockout_after_max_failed_attempts(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "auth_lockout.db"
    monkeypatch.setenv("ALFABETIA_DB_PATH", str(db_path))
    monkeypatch.setenv("ALFABETIA_FORCE_STUB_LLM", "1")
    monkeypatch.setenv("ALFABETIA_JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setenv("ALFABETIA_LOGIN_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("ALFABETIA_LOGIN_LOCKOUT_MINUTES", "15")

    with TestClient(app) as client:
        app.state.auth.create_user(
            username="participante1",
            password="MiClaveValida!2026",
            role=UserRole.participant,
            participant_pid="p-rural-01",
        )

        # 3 intentos fallidos -> 401 y bloquea la cuenta
        for _ in range(3):
            resp = client.post(
                "/api/v1/auth/login",
                json={"username": "participante1", "password": "incorrecta"},
            )
            assert resp.status_code == 401

        # 4to intento (incluso con contraseña correcta) -> 429 con Retry-After
        locked = client.post(
            "/api/v1/auth/login",
            json={"username": "participante1", "password": "MiClaveValida!2026"},
        )
        assert locked.status_code == 429
        assert int(locked.headers["Retry-After"]) >= 1

        # Simular vencimiento del lockout -> login vuelve a funcionar y limpia contador
        app.state.store.upsert_login_attempt(
            LoginAttemptRecord(
                key="user:participante1",
                failed_count=3,
                first_failed_at=utcnow() - timedelta(minutes=30),
                locked_until=utcnow() - timedelta(seconds=1),
            )
        )
        recovered = client.post(
            "/api/v1/auth/login",
            json={"username": "participante1", "password": "MiClaveValida!2026"},
        )
        assert recovered.status_code == 200
        assert recovered.json()["user"]["participant_pid"] == "p-rural-01"
        assert app.state.store.get_login_attempt("user:participante1") is None
