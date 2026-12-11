"""Tests run against a throwaway database `sonasetu_test` on the same Postgres server.

Override with TEST_DATABASE_URL if needed.
"""
import os
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models import Shop

API_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEST_URL = os.environ.get("TEST_DATABASE_URL") or make_url(settings.DATABASE_URL).set(
    database="sonasetu_test").render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def engine():
    url = make_url(TEST_URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    cfg = Config(os.path.join(API_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(API_DIR, "alembic"))
    cfg.attributes["url"] = TEST_URL
    command.upgrade(cfg, "head")

    eng = create_engine(TEST_URL)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def Session(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def session(Session):
    with Session() as s:
        yield s


@pytest.fixture
def api(Session):
    """TestClient wired to the test database."""
    from fastapi.testclient import TestClient

    from app.db import get_session
    from app.main import app

    def override():
        with Session() as s:
            yield s

    app.dependency_overrides[get_session] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def karigar_id(Session):
    from app.models import Karigar, User
    with Session() as s:
        user = User(id=uuid.uuid4(), role="karigar", name="Test Karigar", language="bn")
        s.add(user)
        s.flush()
        k = Karigar(id=uuid.uuid4(), user_id=user.id, skills=["filigree"], languages=["bn"])
        s.add(k)
        s.commit()
        return k.id


@pytest.fixture
def shop_id(Session):
    """A fresh shop per test, so every test has its own chain."""
    with Session() as s:
        shop = Shop(id=uuid.uuid4(), name="Test Jewellers", state_code="29")
        s.add(shop)
        s.commit()
        return shop.id
