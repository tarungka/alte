import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://alte:alte@localhost:5432/alte_test"
)
os.environ.setdefault("ALTE_TOKEN", "test-token")
os.environ.setdefault("GEMINI_API_KEY", "test-key")
os.environ.setdefault("ARTIFACT_STORAGE_DIR", "./data/test-artifacts")

from alte_server.models import Base  # noqa: E402


@pytest.fixture(scope="session")
def engine():
    admin = create_engine(
        "postgresql+psycopg://alte:alte@localhost:5432/postgres",
        future=True, isolation_level="AUTOCOMMIT",
    )
    with admin.connect() as conn:
        conn.execute(text("DROP DATABASE IF EXISTS alte_test"))
        conn.execute(text("CREATE DATABASE alte_test"))
    admin.dispose()

    eng = create_engine(os.environ["DATABASE_URL"], future=True)
    with eng.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine):
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    session = SessionLocal()
    # clean slate per test
    for tbl in reversed(Base.metadata.sorted_tables):
        session.execute(tbl.delete())
    session.commit()
    yield session
    session.close()
