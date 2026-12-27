import os
import re
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Tuple

from app.core.config import settings


class StorageError(Exception):
    """Raised when file storage operations fail."""


def sanitize_display_filename(filename: str) -> str:
    """Strip directory components and unsafe characters for display metadata only."""
    base = os.path.basename(filename or "document")
    cleaned = re.sub(r"[^A-Za-z0-9._ \-()]", "_", base).strip()
    return (cleaned or "document")[:200]


class FileStorageBackend(ABC):
    @abstractmethod
    def save_bytes(self, content: bytes, extension: str) -> Tuple[str, str]:
        """Persist bytes with a random internal filename. Returns (storage_key, storage_ref)."""

    @abstractmethod
    def read_bytes(self, storage_path: str) -> bytes:
        """Read previously stored file bytes (authorized server-side access only)."""

    @abstractmethod
    def exists(self, storage_path: str) -> bool:
        """Check whether a stored object exists."""

    @abstractmethod
    def delete_file(self, storage_path: str) -> bool:
        """Delete a previously stored file if it exists."""

    @abstractmethod
    def health_check(self) -> Tuple[bool, str]:
        """Check whether storage root is accessible/writable."""


class LocalFileStorage(FileStorageBackend):
    def __init__(self, root_dir: str):
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, target_path: str) -> Path:
        candidate = Path(target_path)
        if not candidate.is_absolute():
            resolved = (self.root / candidate.name).resolve()
        else:
            resolved = candidate.resolve()
        if self.root != resolved and self.root not in resolved.parents:
            raise StorageError("Invalid storage path outside configured root.")
        return resolved

    def save_bytes(self, content: bytes, extension: str) -> Tuple[str, str]:
        ext = extension.lower() if extension.startswith(".") else f".{extension.lower()}"
        if not re.fullmatch(r"\.[a-z0-9]{1,8}", ext):
            raise StorageError("Invalid file extension.")
        storage_key = f"{uuid.uuid4().hex}{ext}"
        dest = (self.root / storage_key).resolve()
        if self.root not in dest.parents:
            raise StorageError("Path traversal detected.")
        dest.write_bytes(content)
        return storage_key, str(dest)

    def read_bytes(self, storage_path: str) -> bytes:
        target = self._safe_resolve(storage_path)
        if not target.exists() or not target.is_file():
            raise StorageError("Stored file not found.")
        return target.read_bytes()

    def exists(self, storage_path: str) -> bool:
        try:
            target = self._safe_resolve(storage_path)
            return target.exists() and target.is_file()
        except StorageError:
            return False

    def delete_file(self, storage_path: str) -> bool:
        try:
            target = self._safe_resolve(storage_path)
            if target.exists() and target.is_file():
                target.unlink()
                return True
            return False
        except StorageError:
            return False

    def health_check(self) -> Tuple[bool, str]:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            probe = self.root / f".probe_{uuid.uuid4().hex}"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return True, "ok"
        except Exception as exc:
            return False, type(exc).__name__


class VercelBlobStorageAdapter(FileStorageBackend):
    """
    Production private file storage adapter backed by Vercel Blob (`vercel-blob>=0.5.0`).
    Always enforces `access="private"` so candidate resumes are never publicly readable.
    Uses Vercel OIDC / BLOB_READ_WRITE_TOKEN injected automatically by linked Blob store.
    Stores only the non-guessable private pathname in the database (never a public URL).
    """

    def __init__(self, prefix: str = "resumes"):
        safe_prefix = re.sub(r"[^a-zA-Z0-9_\-]", "", (prefix or "resumes")).strip("/")
        self.prefix = safe_prefix or "resumes"

    def _validate_pathname(self, storage_path: str) -> str:
        path = (storage_path or "").strip()
        if not path or ".." in path or path.startswith("/"):
            raise StorageError("Invalid private blob pathname.")
        return path

    def save_bytes(self, content: bytes, extension: str) -> Tuple[str, str]:
        ext = extension.lower() if extension.startswith(".") else f".{extension.lower()}"
        if not re.fullmatch(r"\.[a-z0-9]{1,8}", ext):
            raise StorageError("Invalid file extension.")
        content_type_map = {
            ".pdf": "application/pdf",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".txt": "text/plain",
        }
        pathname = f"{self.prefix}/{uuid.uuid4().hex}{ext}"
        try:
            from vercel.blob import sync as blob_sync

            result = blob_sync.put_blob(
                pathname,
                content,
                access="private",
                content_type=content_type_map.get(ext, "application/octet-stream"),
                add_random_suffix=False,
                allow_overwrite=False,
            )
            # Persist only the private pathname identifier (never expose a URL)
            return result.pathname, result.pathname
        except Exception as exc:
            raise StorageError(f"Vercel Blob upload failed: {type(exc).__name__}") from exc

    def read_bytes(self, storage_path: str) -> bytes:
        pathname = self._validate_pathname(storage_path)
        try:
            from vercel.blob import sync as blob_sync

            result = blob_sync.get_blob(pathname, access="private")
            return result.body
        except Exception as exc:
            raise StorageError(f"Vercel Blob read failed: {type(exc).__name__}") from exc

    def exists(self, storage_path: str) -> bool:
        try:
            pathname = self._validate_pathname(storage_path)
            from vercel.blob import sync as blob_sync

            blob_sync.head_blob(pathname)
            return True
        except Exception:
            return False

    def delete_file(self, storage_path: str) -> bool:
        try:
            pathname = self._validate_pathname(storage_path)
            from vercel.blob import sync as blob_sync

            blob_sync.delete_blob(pathname)
            return True
        except Exception:
            return False

    def health_check(self) -> Tuple[bool, str]:
        try:
            import vercel.blob  # noqa: F401
        except ImportError:
            return False, "missing_vercel_blob_sdk"
        has_creds = bool(
            os.environ.get("BLOB_READ_WRITE_TOKEN")
            or os.environ.get("VERCEL_OIDC_TOKEN")
            or os.environ.get("BLOB_STORE_ID")
        )
        return has_creds, "ok_private_blob" if has_creds else "missing_blob_credentials"


class S3StorageAdapter(FileStorageBackend):
    """
    Placeholder adapter for cloud object storage deployments.
    Configure STORAGE_BACKEND=s3 with boto3 installed and S3_BUCKET/S3_REGION env vars.
    """
    def __init__(self, bucket: str, region: str = "", endpoint_url: str = ""):
        self.bucket = bucket
        self.region = region
        self.endpoint_url = endpoint_url

    def _not_ready(self):
        raise StorageError(
            "S3 storage adapter requires boto3 and valid S3_BUCKET/S3_REGION credentials. "
            "Use STORAGE_BACKEND=vercel_blob or STORAGE_BACKEND=local."
        )

    def save_bytes(self, content: bytes, extension: str) -> Tuple[str, str]:
        self._not_ready()

    def read_bytes(self, storage_path: str) -> bytes:
        self._not_ready()

    def exists(self, storage_path: str) -> bool:
        return False

    def delete_file(self, storage_path: str) -> bool:
        self._not_ready()

    def health_check(self) -> Tuple[bool, str]:
        return False, "s3_adapter_placeholder"


_storage_instance: FileStorageBackend | None = None


def get_storage_backend() -> FileStorageBackend:
    global _storage_instance
    if _storage_instance is None:
        if settings.STORAGE_BACKEND == "vercel_blob":
            _storage_instance = VercelBlobStorageAdapter(prefix=settings.VERCEL_BLOB_PREFIX)
        elif settings.STORAGE_BACKEND == "s3":
            _storage_instance = S3StorageAdapter(
                bucket=settings.S3_BUCKET,
                region=settings.S3_REGION,
                endpoint_url=settings.S3_ENDPOINT_URL,
            )
        else:
            _storage_instance = LocalFileStorage(settings.UPLOAD_DIR)
    return _storage_instance


def reset_storage_backend() -> None:
    """Used in tests after changing UPLOAD_DIR settings."""
    global _storage_instance
    _storage_instance = None
