import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

_temp_dir = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_temp_dir.name, 'tests.db')}"
os.environ["STORAGE_DIR"] = os.path.join(_temp_dir.name, "storage")

from app.database import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def db():
    with Session(engine) as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    _temp_dir.cleanup()
