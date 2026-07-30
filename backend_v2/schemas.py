from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class IngredientOut(BaseModel):
    id: int
    recipe_id: int
    sequence: int
    raw_text: str
    quantity: Optional[str] = None
    unit: Optional[str] = None
    ingredient_name: Optional[str] = None
    normalized_name: Optional[str] = None
    preparation: Optional[str] = None

    class Config:
        from_attributes = True


class StepOut(BaseModel):
    id: int
    recipe_id: int
    sequence: int
    instruction_text: str
    source_line_start: Optional[int] = None
    source_line_end: Optional[int] = None

    class Config:
        from_attributes = True


class RecipeOut(BaseModel):
    id: int
    title: str
    yield_text: Optional[str] = None
    notes: Optional[str] = None
    raw_source_excerpt: str
    source_start_line: int
    source_end_line: int
    confidence: Optional[float] = None
    review_status: str
    book_id: int
    source_segment_id: int
    extraction_run_id: int
    ingredients: List[IngredientOut] = []
    steps: List[StepOut] = []

    class Config:
        from_attributes = True


class RecipeListItem(BaseModel):
    id: int
    title: str
    review_status: str
    book_title: str
    ingredient_count: int
    step_count: int
    confidence: Optional[float] = None


class RecipeListOut(BaseModel):
    total: int
    recipes: List[RecipeListItem]


class BookOut(BaseModel):
    id: int
    gutenberg_id: int
    title: str
    author: str
    subjects: List[Any] = []
    recipe_count: int = 0

    class Config:
        from_attributes = True


class BookDetailOut(BaseModel):
    id: int
    gutenberg_id: int
    title: str
    author: str
    subjects: List[Any] = []
    recipe_count: int = 0
    recipes: List[RecipeListItem] = []


class BookListOut(BaseModel):
    total: int
    books: List[BookOut]


class ExtractionCreate(BaseModel):
    gutenberg_id: int
    file_path: str
    title: str = ""
    author: str = ""


class ExtractionRunOut(BaseModel):
    id: int
    source_document_id: int
    provider: str
    model: str
    prompt_version: str
    schema_version: str
    status: str
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    request_count: int = 0
    cost_estimate_usd: float = 0.0

    class Config:
        from_attributes = True


class ExtractionRunListOut(BaseModel):
    total: int
    runs: List[ExtractionRunOut]


class ExtractionRunSummaryOut(BaseModel):
    run_id: int
    book_id: int
    source_document_id: int
    segment_count: int
    recipe_count: int
    status: str
    request_count: int = 0
    cost_estimate_usd: float = 0.0


class ReviewFlagCreate(BaseModel):
    flag_type: str
    details: Dict[str, Any] = {}


class ReviewFlagOut(BaseModel):
    id: int
    recipe_id: int
    flag_type: str
    details: Dict[str, Any]
    resolved: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ReviewStatusUpdate(BaseModel):
    action: str
    reason: Optional[str] = None


class RecipeReviewOut(BaseModel):
    id: int
    title: str
    review_status: str
    confidence: Optional[float] = None
    flags: List[ReviewFlagOut] = []
    source_start_line: int
    source_end_line: int
    raw_source_excerpt: str

    class Config:
        from_attributes = True


class RecipeReviewListOut(BaseModel):
    total: int
    recipes: List[RecipeReviewOut]


class IngredientMatchRequest(BaseModel):
    ingredients: List[str]
    match_all: bool = True
    include_unreviewed: bool = False
    limit: int = 50


class RecipeSearchMatch(BaseModel):
    recipe: RecipeListItem
    match_count: int = 0
    total_ingredients: int = 0
    match_ratio: float = 0.0


class RecipeIngredientSearchOut(BaseModel):
    total: int
    results: List[RecipeSearchMatch]


class BulkReviewRequest(BaseModel):
    recipe_ids: List[int]
    reason: Optional[str] = None


class BulkReviewResponse(BaseModel):
    succeeded: int
    failed: int
    errors: List[Dict[str, Any]] = []


class SearchRequest(BaseModel):
    query: str
    limit: int = 50
