import pytest

from main import app
from services.cache import cache


@pytest.fixture(autouse=True)
def isolate_app_state():
    """Each test starts with an empty upstream cache and no dependency overrides."""
    cache.clear()
    yield
    cache.clear()
    app.dependency_overrides.clear()
