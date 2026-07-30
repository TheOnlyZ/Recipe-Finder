from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend_v2.models import Recipe, RecipeIngredient


def get_recipe_by_id(session: Session, recipe_id: int) -> Optional[Recipe]:
    return session.query(Recipe).filter(Recipe.id == recipe_id).first()


def list_recipes(
    session: Session,
    review_status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[Recipe], int]:
    query = session.query(Recipe)
    if review_status:
        query = query.filter(Recipe.review_status == review_status)
    total = query.count()
    recipes = query.order_by(Recipe.id).offset(offset).limit(limit).all()
    return recipes, total


def search_recipes_by_title(
    session: Session,
    query: str,
    limit: int = 50,
) -> List[Recipe]:
    return (
        session.query(Recipe)
        .filter(Recipe.title.ilike(f"%{query}%"))
        .order_by(Recipe.id)
        .limit(limit)
        .all()
    )


def _collect_ingredient_words(session: Session) -> Dict[int, Recipe]:
    recipes_map: Dict[int, Recipe] = {}
    ings = session.query(RecipeIngredient).all()
    for ing in ings:
        recipes_map.setdefault(ing.recipe_id, ing.recipe)
    return recipes_map


def search_recipes_by_ingredients(
    session: Session,
    ingredients: List[str],
    match_all: bool = True,
    include_unreviewed: bool = False,
    limit: int = 50,
) -> List[Tuple[Recipe, int, int, float]]:
    if not ingredients:
        return []

    query = session.query(Recipe).outerjoin(RecipeIngredient)
    status_filter = ()
    if not include_unreviewed:
        status_filter = (Recipe.review_status.in_(["approved"]),)
    else:
        status_filter = (Recipe.review_status.in_(["approved", "pending"]),)

    matched: Dict[int, Recipe] = {}
    for ing_name in ingredients:
        normalized = ing_name.strip().lower()
        q = session.query(Recipe).join(RecipeIngredient).filter(
            RecipeIngredient.ingredient_name.ilike(f"%{normalized}%"),
            *status_filter,
        )
        for r in q:
            matched.setdefault(r.id, r)

    candidate_ids = list(matched.keys())
    if not candidate_ids:
        return []

    result: List[Tuple[Recipe, int, int, float]] = []
    for rid in candidate_ids:
        recipe = matched[rid]
        recipe_ings = recipe.ingredients or []
        ing_words = set()
        for ing in recipe_ings:
            name = (ing.ingredient_name or "").strip().lower()
            raw = (ing.raw_text or "").strip().lower()
            if name:
                ing_words.add(name)
            if raw:
                for word in raw.replace(",", " ").split():
                    word = word.strip(".,;:'\"")
                    if word:
                        ing_words.add(word)

        query_terms = set(i.strip().lower() for i in ingredients)
        exact_matches = query_terms & ing_words

        if match_all and len(exact_matches) != len(query_terms):
            continue
        if not match_all and not exact_matches:
            continue

        ratio = len(exact_matches) / len(query_terms) if query_terms else 0.0
        result.append((recipe, len(exact_matches), len(recipe_ings), round(ratio, 2)))

    result.sort(key=lambda x: (-x[1], -x[3], x[0].id))
    return result[:limit]
