#!/usr/bin/env python3
"""
Create or reset the v2 recipe database.

Usage:
    python -m migration.create_v2_database

This script creates all tables defined in backend_v2.models.
It does not touch the legacy data/recipes.db.
"""

import logging
import sys

from backend_v2.database import DB_PATH, engine, init_db

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


def create_v2_database():
    logger.info("Creating v2 database at %s", DB_PATH)
    init_db()
    from sqlalchemy import inspect
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    logger.info("Tables created successfully: %s", ", ".join(tables))
    return True


if __name__ == "__main__":
    success = create_v2_database()
    sys.exit(0 if success else 1)
