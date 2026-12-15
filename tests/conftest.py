import os

# Настройки тестового окружения.
# Важно: устанавливаем их ДО импорта FastAPI-приложения.
os.environ["DATABASE_URL"] = (
    "postgresql+asyncpg://fooddiary:fooddiary@localhost:5432/fooddiary_test"
)
os.environ["SECRET_KEY"] = "ci-only-secret"
os.environ["COOKIE_PATH"] = "/users"
os.environ["COOKIE_SECURE"] = "false"

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
