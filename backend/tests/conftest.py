"""
Isolated pytest configuration.
GUARANTEES tests NEVER touch or drop tables in the real application SQLite or PostgreSQL database.
"""
import os
import tempfile
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Set safe test environment BEFORE importing application modules
_TEST_TMPDIR = tempfile.TemporaryDirectory(prefix="hireflow_pytest_")
_TEST_DB_PATH = os.path.join(_TEST_TMPDIR.name, "test_hireflow.db")
_TEST_UPLOAD_DIR = os.path.join(_TEST_TMPDIR.name, "uploads")
os.makedirs(_TEST_UPLOAD_DIR, exist_ok=True)

TEST_DATABASE_URL = f"sqlite+aiosqlite:///{_TEST_DB_PATH.replace(os.sep, '/')}"

os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["UPLOAD_DIR"] = _TEST_UPLOAD_DIR
os.environ["AUTH_ENABLED"] = "false"
os.environ["ENABLE_DEMO_ENDPOINT"] = "true"
os.environ["AUTO_CREATE_TABLES_ON_STARTUP"] = "false"

from app.core.config import settings  # noqa: E402
from app.core.database import Base, get_db  # noqa: E402
from app.services.storage_service import reset_storage_backend  # noqa: E402
import app.models  # noqa: E402, F401
from app.main import app  # noqa: E402

# Hard safety guard against accidental production/dev DB usage
if "hireflow_pytest_" not in str(settings.DATABASE_URL) and ":memory:" not in str(settings.DATABASE_URL):
    raise RuntimeError(f"REFUSING TO RUN TESTS against non-isolated DATABASE_URL: {settings.DATABASE_URL}")

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)


@event.listens_for(test_engine.sync_engine, "connect")
def _enable_sqlite_fks(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def _override_get_db():
    async with TestSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


app.dependency_overrides[get_db] = _override_get_db


@pytest_asyncio.fixture(autouse=True)
async def prepare_database():
    settings.UPLOAD_DIR = _TEST_UPLOAD_DIR
    reset_storage_backend()
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()


@pytest_asyncio.fixture
async def async_client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def db():
    async with TestSessionLocal() as session:
        yield session
