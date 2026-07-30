from sqlalchemy import text


def test_v2_session_uses_configured_database(monkeypatch, tmp_path):
    from backend.config import get_settings
    from backend.database import get_v2_session

    db_path = tmp_path / "recipes_v2_test.db"
    monkeypatch.setenv("RECIPE_DB_URL", f"sqlite:///{db_path}")
    get_settings.cache_clear()

    session = get_v2_session()
    try:
        assert session.execute(text("select 1")).scalar_one() == 1
    finally:
        session.close()

    assert db_path.exists()


def test_current_api_import_still_works():
    from backend.main import app

    assert app.title == "Recipe Recommender"


def test_alembic_targets_v2_metadata():
    from alembic.config import Config

    from backend.database import V2Base
    import backend.v2.models  # noqa: F401

    config = Config("alembic.ini")

    assert config.get_main_option("script_location") == "migrations"
    assert "recipes" in V2Base.metadata.tables
