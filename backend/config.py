from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"


class Settings(BaseSettings):
    recipe_db_url: str = Field(
        default=f"sqlite:///{DATA_DIR / 'recipes_v2.db'}",
        alias="RECIPE_DB_URL",
    )
    legacy_db_url: str = Field(
        default=f"sqlite:///{DATA_DIR / 'recipes.db'}",
        alias="LEGACY_DB_URL",
    )
    llm_provider: str = Field(default="fake", alias="LLM_PROVIDER")
    llm_model: str = Field(default="fake-recipe-extractor", alias="LLM_MODEL")
    extraction_prompt_version: str = Field(
        default="recipe_extraction_v1",
        alias="EXTRACTION_PROMPT_VERSION",
    )
    extraction_schema_version: str = Field(
        default="recipe_extraction_v1",
        alias="EXTRACTION_SCHEMA_VERSION",
    )
    max_llm_requests_per_run: int = Field(default=100, alias="MAX_LLM_REQUESTS_PER_RUN")
    max_llm_cost_per_run_usd: float = Field(default=5.0, alias="MAX_LLM_COST_PER_RUN_USD")
    llm_request_timeout_seconds: int = Field(default=120, alias="LLM_REQUEST_TIMEOUT_SECONDS")
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_base_url: str = Field(default="", alias="LLM_BASE_URL")
    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def llm_effective_api_key(self) -> str:
        return self.llm_api_key or self.openrouter_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
