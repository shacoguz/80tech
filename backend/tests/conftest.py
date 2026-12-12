import pytest

from main import app
from services.cache import cache
from services.overpass_service import reset_state as reset_overpass
from services.rate_limit import nominatim_limiter


@pytest.fixture(autouse=True)
def isolate_app_state():
    """Each test starts with an empty upstream cache and no dependency overrides."""
    cache.clear()
    nominatim_limiter.reset()
    reset_overpass()
    yield
    cache.clear()
    reset_overpass()
    app.dependency_overrides.clear()
