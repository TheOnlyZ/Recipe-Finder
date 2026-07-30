from backend.config import DATA_DIR, get_settings


def test_default_settings_point_to_separate_v2_database(monkeypatch):
    monkeypatch.setenv("RECIPE_DB_URL", f"sqlite:///{DATA_DIR / 'recipes_v2.db'}")
    monkeypatch.setenv("LEGACY_DB_URL", f"sqlite:///{DATA_DIR / 'recipes.db'}")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    get_settings.cache_clear()
    settings = get_settings()

    assert settings.recipe_db_url == f"sqlite:///{DATA_DIR / 'recipes_v2.db'}"
    assert settings.legacy_db_url == f"sqlite:///{DATA_DIR / 'recipes.db'}"
    assert settings.recipe_db_url != settings.legacy_db_url
    assert settings.llm_provider == "fake"


def test_settings_can_be_overridden_with_environment(monkeypatch, tmp_path):
    db_path = tmp_path / "test_v2.db"
    monkeypatch.setenv("RECIPE_DB_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.recipe_db_url == f"sqlite:///{db_path}"
    assert settings.llm_provider == "openai"
