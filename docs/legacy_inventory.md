# Legacy Inventory

This repository currently contains a working legacy recipe finder and a legacy
heuristic ingestion pipeline. The version-two system must preserve the legacy
database and raw source texts as reference material while building a separate
LLM-driven extraction pipeline.

## Legacy Data

- `data/recipes.db` is the active legacy SQLite database.
- `backups/recipes_legacy.db` is an existing backup copy and is currently
  untracked by git.
- `data/texts/` contains cached Project Gutenberg text files and is reusable as
  source material for v2 extraction.
- `data/pg_catalog.csv` is the cached Project Gutenberg catalog CSV.

Do not mutate `data/recipes.db` during v2 schema or pipeline development. New
development should target `RECIPE_DB_URL`, which defaults to
`sqlite:///data/recipes_v2.db`.

## Legacy Backend

- `backend/main.py` defines the FastAPI app, legacy `/api/*` routes, and static
  frontend serving.
- `backend/database.py` exposes the legacy `Base`, `engine`, `SessionLocal`,
  `init_db()`, and `get_session()` APIs used by the current app.
- `backend/models.py` defines legacy `books` and `recipes` tables.
- `backend/schemas.py` defines legacy response models expected by
  `frontend/index.html`.

The v2 database layer is separate and uses `V2Base` plus `get_v2_session()`.

## Legacy Scraper

- `scraper/catalog.py` downloads and filters the Gutenberg catalog. It can be
  adapted for v2 acquisition metadata.
- `scraper/downloader.py` downloads and caches raw text files. It can be adapted
  for checksums and acquisition status tracking.
- `scraper/parser.py` is the heuristic parser. It is preserved as legacy
  reference material only and should not be expanded into a new parser.
- `scraper/pipeline.py` runs the legacy ingestion pipeline and writes directly
  to `data/recipes.db`. It is not idempotent for recipes and should not be used
  for v2 extraction.

## Legacy Frontend

- `frontend/index.html` is a static React UMD page served by FastAPI.
- It calls `GET /api/search` and `GET /api/recipes/{id}`.
- It assumes legacy recipe fields: `id`, `title`, `ingredients`,
  `instructions`, and `book_id`.

The frontend can remain temporarily while `/api/v2/*` contracts are developed.
