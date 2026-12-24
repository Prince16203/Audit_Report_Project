import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.db import engine, get_db
from app.main import app
from app.models import Membership, Organization, User


@pytest.fixture()
def db():
    """A session whose changes are rolled back after each test."""
    try:
        conn = engine.connect()
    except Exception:
        pytest.skip("Postgres is not available")
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_user(db, org, role, modules=("env", "hs")):
    tag = uuid.uuid4().hex[:8]
    user = User(org_id=org.id, auth_sub=f"test|{tag}", email=f"{role}-{tag}@test.local")
    db.add(user)
    db.flush()
    for m in modules:
        db.add(Membership(org_id=org.id, user_id=user.id, module=m, role=role))
    db.flush()
    return user


@pytest.fixture()
def world(db):
    """One organization with an auditor and a viewer, plus a second organization."""
    org = Organization(name="Test Org")
    other = Organization(name="Other Org")
    db.add_all([org, other])
    db.flush()
    return {
        "auditor": {"X-Dev-User": make_user(db, org, "auditor").email},
        "viewer": {"X-Dev-User": make_user(db, org, "viewer").email},
        "admin": {"X-Dev-User": make_user(db, org, "admin").email},
        "outsider": {"X-Dev-User": make_user(db, other, "auditor").email},
    }