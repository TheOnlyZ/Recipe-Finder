# Recipe-Finder

Project Gutenberg recipe finder with a legacy heuristic parser and an in-progress
version-two LLM extraction architecture.

## Current Status

The existing application still serves the legacy recipe finder from
`data/recipes.db`. Version-two work is being built beside it and targets a
separate SQLite database at `data/recipes_v2.db`.

Do not use the legacy parser as the basis for new extraction work. The v2 system
will use deterministic code for source acquisition, source preparation,
segmentation, validation, idempotency, persistence, and review. Recipe detection
and structured extraction are intended to be LLM-driven.

## Repository Layout

- `backend/`: FastAPI backend and database setup.
- `backend/v2/`: v2 SQLAlchemy models and future v2 API modules.
- `scraper/`: legacy Gutenberg catalog, downloader, parser, and pipeline.
- `frontend/index.html`: combined 4-tab single-file React app (Find Recipes, Browse Books, Review Queue, Extractions).
- `data/texts/`: cached Project Gutenberg source texts.
- `data/recipes.db`: tracked legacy SQLite database.
- `migrations/`: Alembic migrations for the v2 database only.
- `tests/`: pytest tests for configuration, database setup, and v2 models.
- `docs/legacy_inventory.md`: legacy preservation notes.

## Local Setup

Use the existing virtual environment or create one, then install dependencies:

```bash
./.venv/bin/pip install -r requirements.txt
```

If your shell has a normal `python` executable available, equivalent `python -m`
commands are fine. In this repository, verification has been run with
`./.venv/bin/python`.

## Configuration

Configuration is environment-driven via `backend/config.py`. See `.env.example`
for supported variables.

Important defaults:

- `RECIPE_DB_URL=sqlite:///data/recipes_v2.db`
- `LEGACY_DB_URL=sqlite:///data/recipes.db`
- `LLM_PROVIDER=fake`
- `LLM_MODEL=fake-recipe-extractor`

Do not commit `.env` or real API keys.

## Database Migrations

Alembic is configured for the v2 database only. It imports
`backend.database.V2Base` metadata and uses `RECIPE_DB_URL`.

Create or update the local v2 database:

```bash
./.venv/bin/alembic upgrade head
```

The migration creates these v2 tables:

- `books`
- `source_documents`
- `extraction_runs`
- `source_segments`
- `segment_extractions`
- `recipes`
- `recipe_ingredients`
- `recipe_steps`
- `review_events`

`data/recipes_v2.db` is generated locally and ignored by git. The tracked legacy
database `data/recipes.db` must not be modified by v2 migrations.

## Running Tests

```bash
./.venv/bin/python -m pytest
```

The current tests verify config defaults and overrides, v2 session isolation,
legacy app import compatibility, v2 model relationships, and key uniqueness and
check constraints.

## Running The Application

Start the FastAPI server from the project root:

```bash
PYTHONPATH=. ./.venv/bin/uvicorn backend.main:app --reload --port 8000
```

Then open `http://localhost:8000` in a browser. The combined frontend (Find Recipes,
Browse Books, Review Queue, Extractions) is served at the root path. All v2 API
endpoints are also available under `/api/v2/`.

The legacy app (legacy `/api/*` routes backed by `data/recipes.db`) is still
mounted for backward compatibility. The legacy frontend has been replaced by the
combined frontend.

### Seeding Demo Data

After a fresh database (no `data/recipes_v2.db` yet), populate it with demo
recipes so the frontend has content to display:

```bash
PYTHONPATH=. ./.venv/bin/python scripts/seed_demo_data.py
```

This inserts 3 recipes (Gingerbread, Chicken Pudding, Tomato Soup) with
ingredients, steps, and review flags into a new `data/recipes_v2.db`.

### v2 API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v2/books` | List books with pagination |
| GET | `/api/v2/books/{id}` | Book detail with embedded recipes |
| GET | `/api/v2/books/{id}/recipes` | Paginated recipes for a book |
| GET | `/api/v2/recipes` | List recipes, filterable by `review_status` |
| GET | `/api/v2/recipes/search?q=...` | Search recipes by title |
| POST | `/api/v2/recipes/search-by-ingredients` | Search recipes by ingredient list |
| GET | `/api/v2/recipes/{id}` | Full recipe detail with ingredients and steps |
| GET | `/api/v2/recipes/review` | List recipes for review, filterable by status |
| GET | `/api/v2/recipes/{id}/review` | Single recipe with flags |
| POST | `/api/v2/recipes/{id}/flags` | Create a review flag |
| PATCH | `/api/v2/recipes/{id}/flags/{flag_id}/resolve` | Resolve a flag |
| POST | `/api/v2/recipes/{id}/approve` | Approve a recipe |
| POST | `/api/v2/recipes/{id}/reject` | Reject a recipe with optional reason |
| POST | `/api/v2/extractions` | Trigger a new extraction run |
| GET | `/api/v2/extractions` | List extraction runs |
| GET | `/api/v2/extractions/{id}` | Single run status/detail |

## Development Rules

- Preserve `data/recipes.db` as legacy reference material.
- Keep v2 schema and extraction output in `data/recipes_v2.db` or another
  explicit `RECIPE_DB_URL` target.
- Do not expand `scraper/parser.py` into a more complex rule-based parser.
- Keep LLM extraction, validation, review, and public API work separated by
  module and phase.
