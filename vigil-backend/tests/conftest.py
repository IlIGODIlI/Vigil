"""
Shared pytest fixtures for the Vigil backend test suite.

This conftest ensures that the SQLite database has all tables created
before any test module that uses the real app DB (via TestClient(app)).
"""
import os
import tempfile
from pathlib import Path

# Set before the app is imported: tests must never touch the developer's own database or services
_folder = tempfile.TemporaryDirectory(prefix="vigil-tests-", ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = f"sqlite:///{(Path(_folder.name) / 'test.db').as_posix()}"
os.environ["ALLOW_UNVERIFIED_REVIEWER"] = "true"

import pytest
from sqlalchemy import inspect

from app.db.session import engine
from app.db.base import Base


@pytest.fixture(autouse=True, scope="session")
def ensure_db_tables():
    """
    Ensure all SQLAlchemy models are reflected into the test database
    (a temporary file, see above) before any test runs.

    This is a no-op for in-memory SQLite fixtures that call
    Base.metadata.create_all themselves.
    """
    Base.metadata.create_all(bind=engine)
    yield
