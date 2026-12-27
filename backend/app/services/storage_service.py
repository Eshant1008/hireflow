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
        """Persist bytes with a random internal filename. Returns (storage_key, resolved_path)."""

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
            "Use STORAGE_BACKEND=local for single-instance/persistent-volume deployments."
        )

    def save_bytes(self, content: bytes, extension: str) -> Tuple[str, str]:
        self._not_ready()

    def delete_file(self, storage_path: str) -> bool:
        self._not_ready()

    def health_check(self) -> Tuple[bool, str]:
        return bool(self.bucket), "configured" if self.bucket else "missing_s3_bucket"


_storage_instance: FileStorageBackend | None = None


def get_storage_backend() -> FileStorageBackend:
    global _storage_instance
    if _storage_instance is None:
        if settings.STORAGE_BACKEND == "s3":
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
