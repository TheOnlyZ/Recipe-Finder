from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from backend_v2.models import Book, Recipe, RecipeIngredient, RecipeStep


def get_book_by_id(session: Session, book_id: int) -> Optional[Book]:
    return session.query(Book).filter(Book.id == book_id).first()


def get_book_by_gutenberg_id(session: Session, gutenberg_id: int) -> Optional[Book]:
    return session.query(Book).filter(Book.gutenberg_id == gutenberg_id).first()


def list_books(
    session: Session,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[Book], int]:
    total = session.query(Book).count()
    books = session.query(Book).order_by(Book.id).offset(offset).limit(limit).all()
    return books, total


def get_book_recipes(
    session: Session,
    book_id: int,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[Recipe], int]:
    query = session.query(Recipe).filter(Recipe.book_id == book_id)
    total = query.count()
    recipes = query.order_by(Recipe.id).offset(offset).limit(limit).all()
    return recipes, total
