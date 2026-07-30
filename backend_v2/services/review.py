from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend_v2.models import Recipe, ReviewFlag

logger = logging.getLogger(__name__)

REVIEW_STATUSES = frozenset({"pending", "reviewed", "approved", "rejected"})


def list_recipes_for_review(
    session: Session,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[Recipe], int]:
    if status is not None and status not in REVIEW_STATUSES:
        raise ValueError(f"Invalid review status: {status}")
    query = session.query(Recipe)
    if status:
        query = query.filter(Recipe.review_status == status)
    total = query.count()
    recipes = query.order_by(Recipe.id).offset(offset).limit(limit).all()
    return recipes, total


def get_recipe_by_id(session: Session, recipe_id: int) -> Optional[Recipe]:
    return session.query(Recipe).filter(Recipe.id == recipe_id).first()


def get_recipe_flags(session: Session, recipe_id: int) -> List[ReviewFlag]:
    return (
        session.query(ReviewFlag)
        .filter(ReviewFlag.recipe_id == recipe_id)
        .order_by(ReviewFlag.id)
        .all()
    )


def create_flag(
    session: Session,
    recipe_id: int,
    flag_type: str,
    details: Optional[Dict[str, Any]] = None,
) -> ReviewFlag:
    recipe = get_recipe_by_id(session, recipe_id)
    if recipe is None:
        raise ValueError(f"Recipe {recipe_id} not found")

    flag = ReviewFlag(
        recipe_id=recipe_id,
        flag_type=flag_type,
        details=details or {},
        resolved=False,
    )
    session.add(flag)
    session.commit()
    logger.info("Created flag %d (type=%s) on recipe %d", flag.id, flag_type, recipe_id)
    return flag


def resolve_flag(session: Session, flag_id: int) -> Optional[ReviewFlag]:
    flag = session.query(ReviewFlag).filter(ReviewFlag.id == flag_id).first()
    if flag is None:
        return None
    flag.resolved = True
    session.commit()
    logger.info("Resolved flag %d on recipe %d", flag.id, flag.recipe_id)
    return flag


def approve_recipe(session: Session, recipe_id: int) -> Optional[Recipe]:
    recipe = get_recipe_by_id(session, recipe_id)
    if recipe is None:
        return None
    recipe.review_status = "approved"
    session.commit()
    logger.info("Approved recipe %d", recipe_id)
    return recipe


def bulk_approve_recipes(
    session: Session, recipe_ids: List[int]
) -> tuple[int, int, List[Dict[str, Any]]]:
    succeeded = 0
    failed = 0
    errors: List[Dict[str, Any]] = []
    for rid in recipe_ids:
        recipe = approve_recipe(session, rid)
        if recipe is None:
            failed += 1
            errors.append({"recipe_id": rid, "error": "Not found"})
        else:
            succeeded += 1
    return succeeded, failed, errors


def bulk_reject_recipes(
    session: Session, recipe_ids: List[int], reason: Optional[str] = None
) -> tuple[int, int, List[Dict[str, Any]]]:
    succeeded = 0
    failed = 0
    errors: List[Dict[str, Any]] = []
    for rid in recipe_ids:
        recipe = reject_recipe(session, rid, reason=reason)
        if recipe is None:
            failed += 1
            errors.append({"recipe_id": rid, "error": "Not found"})
        else:
            succeeded += 1
    return succeeded, failed, errors


def reject_recipe(
    session: Session, recipe_id: int, reason: Optional[str] = None
) -> Optional[Recipe]:
    recipe = get_recipe_by_id(session, recipe_id)
    if recipe is None:
        return None
    recipe.review_status = "rejected"
    if reason:
        flag = ReviewFlag(
            recipe_id=recipe_id,
            flag_type="rejection_reason",
            details={"reason": reason},
            resolved=True,
        )
        session.add(flag)
    session.commit()
    logger.info("Rejected recipe %d%s", recipe_id, f" ({reason})" if reason else "")
    return recipe
