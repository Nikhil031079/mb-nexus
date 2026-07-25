import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def api_dir():
    return Path(__file__).resolve().parent.parent / "apps" / "api"


@pytest.fixture(scope="session")
def client(api_dir):
    sys.path.insert(0, str(api_dir))
    from app.main import app
    return TestClient(app)
