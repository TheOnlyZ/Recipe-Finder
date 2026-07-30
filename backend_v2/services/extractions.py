from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from backend_v2.models import ExtractionRun
from backend_v2.orchestrator import run_full_extraction as orchestrator_run
from extractor.llm_client import LLMClient

logger = logging.getLogger(__name__)


def trigger_extraction(
    gutenberg_id: int,
    file_path: str,
    title: str = "",
    author: str = "",
    llm_client: Optional[LLMClient] = None,
):
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    return orchestrator_run(
        gutenberg_id=gutenberg_id,
        file_path=path,
        title=title,
        author=author,
        llm_client=llm_client,
    )


def get_extraction_run(session: Session, run_id: int) -> Optional[ExtractionRun]:
    return session.query(ExtractionRun).filter(ExtractionRun.id == run_id).first()


def list_extraction_runs(
    session: Session,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[ExtractionRun], int]:
    query = session.query(ExtractionRun)
    if status:
        query = query.filter(ExtractionRun.status == status)
    total = query.count()
    runs = query.order_by(ExtractionRun.id.desc()).offset(offset).limit(limit).all()
    return runs, total
