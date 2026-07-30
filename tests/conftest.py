import pytest


@pytest.fixture(autouse=True)
def reset_settings_and_v2_database(monkeypatch):
    from backend.config import get_settings
    import backend.database as database

    get_settings.cache_clear()
    database._v2_engine = None
    database._v2_session_local = None
    yield
    get_settings.cache_clear()
    if database._v2_engine is not None:
        database._v2_engine.dispose()
    database._v2_engine = None
    database._v2_session_local = None
