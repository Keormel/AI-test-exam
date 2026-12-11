import os
import tempfile
from pathlib import Path

import logging

import pytest

logging.getLogger("httpx2").setLevel(logging.WARNING)

# Isolated database and forced demo AI before the app is imported.
_tmp = Path(tempfile.mkdtemp(prefix="relevo-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["DATA_DIR"] = str(_tmp)
os.environ["AI_MODE"] = "demo"
os.environ["AUTOMATION_WORKER_ENABLED"] = "false"
os.environ["BACKUP_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "true"
os.environ["SECRET_KEY"] = "test-secret"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.seed import reset_and_seed  # noqa: E402


@pytest.fixture()
def client():
    reset_and_seed()
    with TestClient(app) as c:
        yield c


def login(client: TestClient, role: str) -> dict:
    res = client.post("/api/auth/demo-login", json={"role": role})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def login_email(client: TestClient, email: str, password: str = "demo1234") -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}
