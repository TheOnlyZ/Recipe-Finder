# Changelog

## Unreleased

### Added

- Added `source_processor/` package with deterministic Gutenberg text preparation:
  - `__init__.py`: package docstring and responsibilities.
  - `processor.py`: `clean_gutenberg_text()`, `number_lines()`, `create_segments()`, `SEGMENT_SIZE`, `SEGMENT_OVERLAP`.

- Added `backend_v2/` package with simplified v2 database, models, and API schemas:
  - `database.py`: standalone SQLAlchemy setup targeting `data/recipes_v2.db`.
  - `models.py`: Book, SourceDocument, SourceSegment, ExtractionRun, Recipe, RecipeIngredient, RecipeStep, ReviewFlag.
  - `schemas.py`: Pydantic schemas for the v2 public API.
- Added `extractor/` package with the LLM extraction pipeline:
  - `llm_client.py`: configurable LLM client (OpenAI-compatible API, fake fallback).
  - `prompts.py`: system prompt for historical recipe extraction.
  - `validator.py`: source-grounding, schema validation, fingerprint computation.
  - `pipeline.py`: clean_gutenberg_text, line numbering, segment generation, ingest_book, segment_book, extract_recipes_from_segment.
- Added `migration/` package:
  - `create_v2_database.py`: standalone script to create the v2 database.
- Added `prompts/recipe_extraction_v1.txt`: external prompt file.
- Added `tests/test_backend_v2_models.py`: tests for the new backend_v2 schema.
- Added `tests/test_extractor_pipeline.py`: tests for text cleaning and segmentation.
- Added `tests/test_extractor_validator.py`: tests for validation and grounding.

### Added (Phase 4 — extraction framework)

- Refactored `extractor/llm_client.py` with provider abstraction:
  - `ExtractionResult`: dict subclass exposing `prompt_tokens`, `completion_tokens`, `cost_estimate_usd`, and `error`.
  - `LLMProvider` (ABC), `FakeProvider` (deterministic, test-friendly), `OpenAICompatibleProvider` (retry loop, token/cost tracking, pricing table).
  - `LLMClient`: thin wrapper dispatching to provider from settings or injection.
- Added `request_count` (Integer) and `cost_estimate_usd` (Float) columns to `ExtractionRun` in `backend_v2/models.py` for per-run budget enforcement.
- Added `llm_api_key` and `llm_base_url` to `backend/config.py` Settings.
- Updated `extractor/pipeline.py`: `extract_recipes_from_segment` accepts injectable `llm_client`, enforces `max_llm_requests_per_run` / `max_llm_cost_per_run_usd` caps, and tracks usage on `ExtractionRun`.
- Added `tests/test_llm_client.py` (12 tests: provider selection, retry, cost estimation, fake provider determinism).
- Added budget enforcement tests to `tests/test_extractor_pipeline.py` (3 tests).

### Added (Phase 8 — ingredient search + combined frontend)

- Added `search_recipes_by_ingredients()` to `backend_v2/services/recipes.py`:
  - Matches recipes by `ingredient_name` or `raw_text`.
  - Supports `match_all` (must match every ingredient) and `match_any` (default, matches any).
  - Excludes rejected recipes. Returns match count, total ingredient count, and match ratio.
- Added `IngredientMatchRequest`, `RecipeSearchMatch`, `RecipeIngredientSearchOut` schemas to `backend_v2/schemas.py`.
- Added `POST /api/v2/recipes/search-by-ingredients` endpoint to `backend_v2/api.py` (placed before `{recipe_id}` routes for path-overlap safety).
- Added 5 ingredient-search tests to `tests/test_backend_v2_full_api.py`.
- Rewrote `frontend/index.html` as a single-file 4-tab React app (React 18 + Babel standalone via CDN, no build step):
  - **Find Recipes**: ingredient tag input → `POST /api/v2/recipes/search-by-ingredients` → result grid with match badges → recipe detail with ingredients (qty+unit), steps, source excerpt.
  - **Browse Books**: list books → book detail with embedded recipes → same recipe detail view.
  - **Review Queue**: pending recipes with approve/reject/flag/resolve actions (no auth).
  - **Extractions**: trigger form + run summary + run history table with click-through detail.
- Added `scripts/seed_demo_data.py` — inserts 3 demo recipes (Gingerbread approved, Chicken Pudding pending, Tomato Soup pending) with ingredients, steps, and review flags into a fresh `data/recipes_v2.db`.
- 94/94 tests pass.

### Added (Phase 7 — application layer / full v2 API)

- Expanded `backend_v2/schemas.py` with typed schemas for the full API:
  - `IngredientOut`, `StepOut`, `RecipeOut` (full detail with nested ingredients/steps).
  - `RecipeListItem`, `RecipeListOut` (paginated recipe listing).
  - `BookOut`, `BookDetailOut`, `BookListOut` (book listing with recipe counts).
  - `ExtractionCreate`, `ExtractionRunOut`, `ExtractionRunListOut`, `ExtractionRunSummaryOut`.
- Created `backend_v2/services/books.py` with `get_book_by_id()`, `get_book_by_gutenberg_id()`, `list_books()`, `get_book_recipes()`.
- Created `backend_v2/services/recipes.py` with `get_recipe_by_id()`, `list_recipes()`, `search_recipes_by_title()`.
- Created `backend_v2/services/extractions.py` with `trigger_extraction()`, `get_extraction_run()`, `list_extraction_runs()`.
- Expanded `backend_v2/api.py` with all new endpoint groups (static routes before `{id}` routes to prevent path-parameter capture):
  - `GET /api/v2/books` — list books with pagination.
  - `GET /api/v2/books/{id}` — book detail with embedded recipe list.
  - `GET /api/v2/books/{id}/recipes` — paginated recipes for a book.
  - `GET /api/v2/recipes` — list recipes, filterable by `review_status`.
  - `GET /api/v2/recipes/search?q=...` — title search.
  - `GET /api/v2/recipes/{id}` — full recipe detail with ingredients and steps.
  - `POST /api/v2/extractions` — trigger a new extraction run (returns run summary).
  - `GET /api/v2/extractions` — list runs, filterable by status.
  - `GET /api/v2/extractions/{id}` — single run status/detail.
- Added `tests/test_backend_v2_full_api.py` (20 tests):
  - Books: list (with and without data), get by ID (found, not found), book recipes (found, not found).
  - Recipes: list (all, filtered, no match), detail (with ingredients/steps, not found), search (found, empty, no query).
  - Extractions: trigger (creates run, file-not-found error), list (all, filtered), get (found, not found).
- Existing review API endpoints (22 tests), orchestrator (7 tests), pipeline/llm/validator (22 tests), models (7 tests), config/v2-database (11 tests) unchanged — all 89 tests pass.

### Added (Phase 6 — extraction orchestrator)

- Created `backend_v2/orchestrator.py` with `run_full_extraction()`:
  - Auto-creates `Book` record by `gutenberg_id` if missing.
  - Chains `ingest_book()` → `segment_book()` → `extract_recipes_from_segment()` in a single pipeline.
  - Creates `ExtractionRun` with lifecycle management (`created` → `running` → `completed`/`budget_exceeded`/`failed`).
  - Aborts on first segment error (marks run `failed`, sets `error_message`, re-raises).
  - Stops early when budget is exceeded (detects `run.status == "budget_exceeded"` between segments).
  - Returns `ExtractionRunSummary` dataclass with run_id, book_id, segment_ids, recipe_ids, status, request_count, cost_estimate_usd.
- Created `backend_v2/cli.py` with `argparse` entry point:
  - `python -m backend_v2.cli extract --gutenberg-id N --file path/to/text.txt [--title ...] [--author ...]`
  - Prints run summary and exits with appropriate status code.
- Added `tests/test_backend_v2_orchestrator.py` (7 tests):
  - Full extraction creates recipes and persists them.
  - Auto-creates Book when missing; reuses existing Book when present.
  - Budget-exceeded stops run early with correct status.
  - Simulated crash aborts segment loop and marks run `failed`.
  - File-not-found raises `FileNotFoundError`.
  - Idempotent re-run does not duplicate segments/recipes.

### Added (Phase 5 — review workflow API)

- Created `backend_v2/services/review.py` with review business logic:
  - `list_recipes_for_review()`, `create_flag()`, `resolve_flag()`, `approve_recipe()`, `reject_recipe()`.
- Created `backend_v2/api.py` with v2 FastAPI router mounted at `/api/v2`:
  - `GET /api/v2/recipes/review` — list recipes with flags, filterable by status.
  - `GET /api/v2/recipes/{id}/review` — single recipe with flags.
  - `POST /api/v2/recipes/{id}/flags` — create a review flag.
  - `PATCH /api/v2/recipes/{id}/flags/{flag_id}/resolve` — resolve a flag.
  - `POST /api/v2/recipes/{id}/approve` — approve a recipe.
  - `POST /api/v2/recipes/{id}/reject` — reject a recipe with optional reason.
- Added `created_at` column to `ReviewFlag` model in `backend_v2/models.py`.
- Added review schemas (`ReviewFlagCreate`, `ReviewFlagOut`, `ReviewStatusUpdate`, `RecipeReviewOut`, `RecipeReviewListOut`) to `backend_v2/schemas.py`.
- Mounted v2 router on the legacy FastAPI app in `backend/main.py`.
- Added `tests/test_backend_v2_review_api.py` (22 tests: service layer and API endpoint coverage).

### Changed

- Marked `scraper/parser.py` as LEGACY with a prominent header comment.
- Updated `CHANGELOG.md` with this phase's additions.
- Added separate v2 database base/session helpers in `backend/database.py` while
  preserving legacy database APIs.
- Added Alembic migration scaffolding for the v2 database.
- Added initial v2 SQLAlchemy schema models:
  - `Book`
  - `SourceDocument`
  - `ExtractionRun`
  - `SourceSegment`
  - `SegmentExtraction`
  - `Recipe`
  - `RecipeIngredient`
  - `RecipeStep`
  - `ReviewEvent`
- Added initial Alembic migration `20260715_0001_create_v2_schema`.
- Added pytest coverage for configuration, v2 database sessions, legacy app
  import compatibility, v2 relationships, uniqueness constraints, and check
  constraints.
- Added `.env.example` with non-secret local configuration defaults.
- Added `docs/legacy_inventory.md` documenting legacy preservation boundaries.

### Changed

- Extracted text preparation functions (`clean_gutenberg_text`, `number_lines`,
  `create_segments`) from `extractor/pipeline.py` into the new
  `source_processor/processor.py` module per the architecture document.
- Updated `extractor/pipeline.py` to import from `source_processor.processor`.
- Updated tests to import from `source_processor` directly.

- Updated `requirements.txt` with migration, testing, configuration, and explicit
  certificate dependencies.
- Updated `.gitignore` to ignore generated v2 database files and local backups.
- Expanded `README.md` with setup, configuration, migration, testing, and legacy
  preservation notes.

### Notes

- `data/recipes.db` remains the tracked legacy database and is not targeted by v2
  migrations.
- `data/recipes_v2.db` is generated locally by Alembic and ignored by git.
