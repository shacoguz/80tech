import pytest

from main import app
from services.cache import cache
from services.rate_limit import nominatim_limiter


@pytest.fixture(autouse=True)
def isolate_app_state():
    """Each test starts with an empty upstream cache and no dependency overrides."""
    cache.clear()
    nominatim_limiter.reset()
    yield
    cache.clear()
    app.dependency_overrides.clear()
