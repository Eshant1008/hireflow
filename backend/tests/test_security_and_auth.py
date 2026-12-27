import pytest
from app.core.config import settings
from app.core.security import hash_password, verify_password
from app.services.doc_parser import validate_upload_file, DocumentParsingError
from app.services.storage_service import sanitize_display_filename, LocalFileStorage


def test_password_scrypt_roundtrip():
    hashed = hash_password("StrongPass123!")
    assert hashed.startswith("scrypt$")
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_upload_validation_blocks_unsupported_and_bad_signatures():
    # Binary .doc must be rejected
    with pytest.raises(DocumentParsingError):
        validate_upload_file("resume.doc", b"fake binary", "application/msword")

    # Spoofed PDF extension without %PDF- signature must be rejected
    with pytest.raises(DocumentParsingError):
        validate_upload_file("evil.pdf", b"#!/bin/sh echo pwn", "application/pdf")

    # Oversized file rejected
    too_big = b"%PDF-" + (b"0" * (settings.MAX_UPLOAD_SIZE_BYTES + 1))
    with pytest.raises(DocumentParsingError):
        validate_upload_file("huge.pdf", too_big, "application/pdf")


def test_path_traversal_sanitization_and_storage(tmp_path):
    display = sanitize_display_filename("../../etc/passwd.pdf")
    assert ".." not in display
    assert "/" not in display

    storage = LocalFileStorage(str(tmp_path))
    key, path = storage.save_bytes(b"%PDF-1.4 demo", ".pdf")
    assert key.endswith(".pdf")
    assert ".." not in key
    assert storage.delete_file(path) is True


@pytest.mark.asyncio
async def test_auth_bootstrap_login_rbac_and_logout(async_client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)

    # Unauthenticated request must fail 401
    unauth = await async_client.get("/api/v1/jobs")
    assert unauth.status_code == 401

    # One-time bootstrap admin
    boot = await async_client.post(
        "/api/v1/auth/bootstrap",
        json={"email": "admin@test.example", "full_name": "Admin User", "password": "AdminPassword123!"},
    )
    assert boot.status_code == 201
    admin_token = boot.json()["access_token"]

    # Second bootstrap must be blocked (no public signup)
    boot2 = await async_client.post(
        "/api/v1/auth/bootstrap",
        json={"email": "attacker@test.example", "full_name": "Attacker", "password": "Password123!"},
    )
    assert boot2.status_code == 403

    # Admin can provision a recruiter
    create_rec = await async_client.post(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"email": "recruiter@test.example", "full_name": "Rec User", "password": "RecPassword123!", "role": "recruiter"},
    )
    assert create_rec.status_code == 201

    # Recruiter login works
    rec_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "recruiter@test.example", "password": "RecPassword123!"},
    )
    assert rec_login.status_code == 200
    rec_token = rec_login.json()["access_token"]

    # Recruiter cannot access admin-only /auth/users or /demo/seed
    assert (await async_client.get("/api/v1/auth/users", headers={"Authorization": f"Bearer {rec_token}"})).status_code == 403
    assert (await async_client.post("/api/v1/demo/seed", headers={"Authorization": f"Bearer {rec_token}"})).status_code == 403

    # Logout revokes session
    await async_client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {rec_token}"})
    assert (await async_client.get("/api/v1/jobs", headers={"Authorization": f"Bearer {rec_token}"})).status_code == 401
