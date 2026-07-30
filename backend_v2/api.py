from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend_v2.database import SessionLocal
from backend_v2.schemas import (
    BookDetailOut,
    BookListOut,
    BookOut,
    BulkReviewRequest,
    BulkReviewResponse,
    ExtractionCreate,
    ExtractionRunListOut,
    ExtractionRunOut,
    ExtractionRunSummaryOut,
    IngredientMatchRequest,
    IngredientOut,
    RecipeIngredientSearchOut,
    RecipeListOut,
    RecipeListItem,
    RecipeOut,
    RecipeReviewListOut,
    RecipeReviewOut,
    RecipeSearchMatch,
    ReviewFlagCreate,
    ReviewFlagOut,
    ReviewStatusUpdate,
    StepOut,
)
from backend_v2.services.books import get_book_by_id, get_book_recipes, list_books
from backend_v2.services.extractions import (
    get_extraction_run,
    list_extraction_runs,
    trigger_extraction,
)
from backend_v2.services.recipes import (
    get_recipe_by_id,
    list_recipes,
    search_recipes_by_ingredients,
    search_recipes_by_title,
)
from backend_v2.services.review import (
    approve_recipe,
    bulk_approve_recipes,
    bulk_reject_recipes,
    create_flag,
    get_recipe_flags,
    list_recipes_for_review,
    reject_recipe,
    resolve_flag,
)

router = APIRouter(prefix="/api/v2")


def _get_db() -> Session:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


# ── Books ────────────────────────────────────────────────────────────────────


@router.get("/books", response_model=BookListOut)
def list_books_endpoint(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(_get_db),
):
    books, total = list_books(db, limit=limit, offset=offset)
    items = [
        BookOut(
            id=b.id,
            gutenberg_id=b.gutenberg_id,
            title=b.title,
            author=b.author,
            subjects=b.subjects or [],
            recipe_count=len(b.recipes),
        )
        for b in books
    ]
    return BookListOut(total=total, books=items)


@router.get("/books/{book_id}", response_model=BookDetailOut)
def get_book_endpoint(book_id: int, db: Session = Depends(_get_db)):
    book = get_book_by_id(db, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    recipes = book.recipes or []
    recipe_items = [
        RecipeListItem(
            id=r.id,
            title=r.title,
            review_status=r.review_status,
            book_title=book.title,
            ingredient_count=len(r.ingredients) if r.ingredients else 0,
            step_count=len(r.steps) if r.steps else 0,
            confidence=r.confidence,
        )
        for r in recipes
    ]
    return BookDetailOut(
        id=book.id,
        gutenberg_id=book.gutenberg_id,
        title=book.title,
        author=book.author,
        subjects=book.subjects or [],
        recipe_count=len(recipes),
        recipes=recipe_items,
    )


@router.get("/books/{book_id}/recipes", response_model=RecipeListOut)
def list_book_recipes_endpoint(
    book_id: int,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(_get_db),
):
    book = get_book_by_id(db, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    recipes, total = get_book_recipes(db, book_id, limit=limit, offset=offset)
    items = [
        RecipeListItem(
            id=r.id,
            title=r.title,
            review_status=r.review_status,
            book_title=book.title,
            ingredient_count=len(r.ingredients) if r.ingredients else 0,
            step_count=len(r.steps) if r.steps else 0,
            confidence=r.confidence,
        )
        for r in recipes
    ]
    return RecipeListOut(total=total, recipes=items)


# ── Recipes (static paths before {recipe_id}) ────────────────────────────────


@router.get("/recipes/review", response_model=RecipeReviewListOut)
def list_recipes_review(
    status: Optional[str] = Query(None, description="Filter by review status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(_get_db),
):
    recipes, total = list_recipes_for_review(db, status=status, limit=limit, offset=offset)
    items = []
    for r in recipes:
        flags = get_recipe_flags(db, r.id)
        items.append(RecipeReviewOut(
            id=r.id,
            title=r.title,
            review_status=r.review_status,
            confidence=r.confidence,
            flags=[ReviewFlagOut(
                id=f.id,
                recipe_id=f.recipe_id,
                flag_type=f.flag_type,
                details=f.details,
                resolved=f.resolved,
                created_at=f.created_at,
            ) for f in flags],
            source_start_line=r.source_start_line,
            source_end_line=r.source_end_line,
            raw_source_excerpt=r.raw_source_excerpt,
        ))
    return RecipeReviewListOut(total=total, recipes=items)


@router.get("/recipes/search", response_model=RecipeListOut)
def search_recipes_endpoint(
    q: str = Query("", description="Search query (title)"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(_get_db),
):
    if not q.strip():
        return RecipeListOut(total=0, recipes=[])
    results = search_recipes_by_title(db, q.strip(), limit=limit)
    items = []
    for r in results:
        book_title = r.book.title if r.book else "Unknown"
        items.append(
            RecipeListItem(
                id=r.id,
                title=r.title,
                review_status=r.review_status,
                book_title=book_title,
                ingredient_count=len(r.ingredients) if r.ingredients else 0,
                step_count=len(r.steps) if r.steps else 0,
                confidence=r.confidence,
            )
        )
    return RecipeListOut(total=len(items), recipes=items)


@router.get("/recipes", response_model=RecipeListOut)
def list_recipes_endpoint(
    review_status: Optional[str] = Query(None, description="Filter by review status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(_get_db),
):
    recipes, total = list_recipes(db, review_status=review_status, limit=limit, offset=offset)
    items = []
    for r in recipes:
        book_title = r.book.title if r.book else "Unknown"
        items.append(
            RecipeListItem(
                id=r.id,
                title=r.title,
                review_status=r.review_status,
                book_title=book_title,
                ingredient_count=len(r.ingredients) if r.ingredients else 0,
                step_count=len(r.steps) if r.steps else 0,
                confidence=r.confidence,
            )
        )
    return RecipeListOut(total=total, recipes=items)


@router.post("/recipes/search-by-ingredients", response_model=RecipeIngredientSearchOut)
def search_by_ingredients_endpoint(body: IngredientMatchRequest, db: Session = Depends(_get_db)):
    matches = search_recipes_by_ingredients(
        db,
        ingredients=body.ingredients,
        match_all=body.match_all,
        include_unreviewed=body.include_unreviewed,
        limit=body.limit,
    )
    items = []
    for recipe, match_count, total_ings, ratio in matches:
        book_title = recipe.book.title if recipe.book else "Unknown"
        items.append(RecipeSearchMatch(
            recipe=RecipeListItem(
                id=recipe.id,
                title=recipe.title,
                review_status=recipe.review_status,
                book_title=book_title,
                ingredient_count=len(recipe.ingredients) if recipe.ingredients else 0,
                step_count=len(recipe.steps) if recipe.steps else 0,
                confidence=recipe.confidence,
            ),
            match_count=match_count,
            total_ingredients=total_ings,
            match_ratio=ratio,
        ))
    return RecipeIngredientSearchOut(total=len(items), results=items)


@router.post("/recipes/bulk-approve", response_model=BulkReviewResponse)
def bulk_approve_endpoint(body: BulkReviewRequest, db: Session = Depends(_get_db)):
    succeeded, failed, errors = bulk_approve_recipes(db, body.recipe_ids)
    return BulkReviewResponse(succeeded=succeeded, failed=failed, errors=errors)


@router.post("/recipes/bulk-reject", response_model=BulkReviewResponse)
def bulk_reject_endpoint(body: BulkReviewRequest, db: Session = Depends(_get_db)):
    succeeded, failed, errors = bulk_reject_recipes(db, body.recipe_ids, reason=body.reason)
    return BulkReviewResponse(succeeded=succeeded, failed=failed, errors=errors)


@router.get("/recipes/{recipe_id}/review", response_model=RecipeReviewOut)
def get_recipe_review(recipe_id: int, db: Session = Depends(_get_db)):
    from backend_v2.services.review import get_recipe_by_id as get_review_recipe

    recipe = get_review_recipe(db, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    flags = get_recipe_flags(db, recipe_id)
    return RecipeReviewOut(
        id=recipe.id,
        title=recipe.title,
        review_status=recipe.review_status,
        confidence=recipe.confidence,
        flags=[ReviewFlagOut(
            id=f.id,
            recipe_id=f.recipe_id,
            flag_type=f.flag_type,
            details=f.details,
            resolved=f.resolved,
            created_at=f.created_at,
        ) for f in flags],
        source_start_line=recipe.source_start_line,
        source_end_line=recipe.source_end_line,
        raw_source_excerpt=recipe.raw_source_excerpt,
    )


@router.post("/recipes/{recipe_id}/flags", response_model=ReviewFlagOut, status_code=201)
def create_recipe_flag(recipe_id: int, body: ReviewFlagCreate, db: Session = Depends(_get_db)):
    try:
        flag = create_flag(db, recipe_id, body.flag_type, body.details)
    except ValueError:
        raise HTTPException(status_code=404, detail="Recipe not found")
    return ReviewFlagOut(
        id=flag.id,
        recipe_id=flag.recipe_id,
        flag_type=flag.flag_type,
        details=flag.details,
        resolved=flag.resolved,
        created_at=flag.created_at,
    )


@router.patch("/recipes/{recipe_id}/flags/{flag_id}/resolve", response_model=ReviewFlagOut)
def resolve_recipe_flag(recipe_id: int, flag_id: int, db: Session = Depends(_get_db)):
    flag = resolve_flag(db, flag_id)
    if flag is None:
        raise HTTPException(status_code=404, detail="Flag not found")
    if flag.recipe_id != recipe_id:
        raise HTTPException(status_code=404, detail="Flag not found for this recipe")
    return ReviewFlagOut(
        id=flag.id,
        recipe_id=flag.recipe_id,
        flag_type=flag.flag_type,
        details=flag.details,
        resolved=flag.resolved,
        created_at=flag.created_at,
    )


@router.post("/recipes/{recipe_id}/approve", response_model=RecipeReviewOut)
def approve_recipe_endpoint(recipe_id: int, db: Session = Depends(_get_db)):
    recipe = approve_recipe(db, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    flags = get_recipe_flags(db, recipe_id)
    return RecipeReviewOut(
        id=recipe.id,
        title=recipe.title,
        review_status=recipe.review_status,
        confidence=recipe.confidence,
        flags=[ReviewFlagOut(
            id=f.id,
            recipe_id=f.recipe_id,
            flag_type=f.flag_type,
            details=f.details,
            resolved=f.resolved,
            created_at=f.created_at,
        ) for f in flags],
        source_start_line=recipe.source_start_line,
        source_end_line=recipe.source_end_line,
        raw_source_excerpt=recipe.raw_source_excerpt,
    )


@router.post("/recipes/{recipe_id}/reject", response_model=RecipeReviewOut)
def reject_recipe_endpoint(
    recipe_id: int,
    body: ReviewStatusUpdate,
    db: Session = Depends(_get_db),
):
    recipe = reject_recipe(db, recipe_id, reason=body.reason)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    flags = get_recipe_flags(db, recipe_id)
    return RecipeReviewOut(
        id=recipe.id,
        title=recipe.title,
        review_status=recipe.review_status,
        confidence=recipe.confidence,
        flags=[ReviewFlagOut(
            id=f.id,
            recipe_id=f.recipe_id,
            flag_type=f.flag_type,
            details=f.details,
            resolved=f.resolved,
            created_at=f.created_at,
        ) for f in flags],
        source_start_line=recipe.source_start_line,
        source_end_line=recipe.source_end_line,
        raw_source_excerpt=recipe.raw_source_excerpt,
    )


@router.get("/recipes/{recipe_id}", response_model=RecipeOut)
def get_recipe_endpoint(recipe_id: int, db: Session = Depends(_get_db)):
    recipe = get_recipe_by_id(db, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    ingredients = []
    if recipe.ingredients:
        for ing in recipe.ingredients:
            ingredients.append(
                IngredientOut(
                    id=ing.id,
                    recipe_id=ing.recipe_id,
                    sequence=ing.sequence,
                    raw_text=ing.raw_text,
                    quantity=ing.quantity,
                    unit=ing.unit,
                    ingredient_name=ing.ingredient_name,
                    normalized_name=ing.normalized_name,
                    preparation=ing.preparation,
                )
            )
    steps = []
    if recipe.steps:
        for s in recipe.steps:
            steps.append(
                StepOut(
                    id=s.id,
                    recipe_id=s.recipe_id,
                    sequence=s.sequence,
                    instruction_text=s.instruction_text,
                    source_line_start=s.source_line_start,
                    source_line_end=s.source_line_end,
                )
            )
    return RecipeOut(
        id=recipe.id,
        title=recipe.title,
        yield_text=recipe.yield_text,
        notes=recipe.notes,
        raw_source_excerpt=recipe.raw_source_excerpt,
        source_start_line=recipe.source_start_line,
        source_end_line=recipe.source_end_line,
        confidence=recipe.confidence,
        review_status=recipe.review_status,
        book_id=recipe.book_id,
        source_segment_id=recipe.source_segment_id,
        extraction_run_id=recipe.extraction_run_id,
        ingredients=ingredients,
        steps=steps,
    )


# ── Extractions ──────────────────────────────────────────────────────────────


@router.post("/extractions", response_model=ExtractionRunSummaryOut, status_code=201)
def create_extraction_endpoint(body: ExtractionCreate):
    try:
        summary = trigger_extraction(
            gutenberg_id=body.gutenberg_id,
            file_path=body.file_path,
            title=body.title,
            author=body.author,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return ExtractionRunSummaryOut(
        run_id=summary.run_id,
        book_id=summary.book_id,
        source_document_id=summary.source_document_id,
        segment_count=len(summary.segment_ids),
        recipe_count=len(summary.recipe_ids),
        status=summary.status,
        request_count=summary.request_count,
        cost_estimate_usd=summary.cost_estimate_usd,
    )


@router.get("/extractions", response_model=ExtractionRunListOut)
def list_extractions_endpoint(
    status: Optional[str] = Query(None, description="Filter by run status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(_get_db),
):
    runs, total = list_extraction_runs(db, status=status, limit=limit, offset=offset)
    items = [
        ExtractionRunOut(
            id=r.id,
            source_document_id=r.source_document_id,
            provider=r.provider,
            model=r.model,
            prompt_version=r.prompt_version,
            schema_version=r.schema_version,
            status=r.status,
            started_at=r.started_at,
            completed_at=r.completed_at,
            error_message=r.error_message,
            request_count=r.request_count or 0,
            cost_estimate_usd=r.cost_estimate_usd or 0.0,
        )
        for r in runs
    ]
    return ExtractionRunListOut(total=total, runs=items)


@router.get("/extractions/{run_id}", response_model=ExtractionRunOut)
def get_extraction_endpoint(run_id: int, db: Session = Depends(_get_db)):
    run = get_extraction_run(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Extraction run not found")
    return ExtractionRunOut(
        id=run.id,
        source_document_id=run.source_document_id,
        provider=run.provider,
        model=run.model,
        prompt_version=run.prompt_version,
        schema_version=run.schema_version,
        status=run.status,
        started_at=run.started_at,
        completed_at=run.completed_at,
        error_message=run.error_message,
        request_count=run.request_count or 0,
        cost_estimate_usd=run.cost_estimate_usd or 0.0,
    )
