import hashlib
from typing import Any


def validate_extraction(
    extraction: dict[str, Any],
    segment_content: str,
    segment_start_line: int,
) -> list[str]:
    errors: list[str] = []

    ext_type = extraction.get("type")

    if ext_type == "not_recipe":
        return errors

    if ext_type == "insufficient_context":
        return errors

    if ext_type == "error":
        return errors

    if ext_type not in ("recipe", "multiple_recipes"):
        errors.append(f"Unknown extraction type: {ext_type}")
        return errors

    recipes = []
    if ext_type == "recipe":
        recipes.append(extraction)
    else:
        recipes.extend(extraction.get("recipes", []))

    for i, recipe in enumerate(recipes):
        _validate_single(recipe, segment_content, segment_start_line, i, errors)

    return errors


def _validate_single(
    recipe: dict[str, Any],
    segment_content: str,
    segment_start_line: int,
    index: int,
    errors: list[str],
) -> None:
    prefix = f"recipe[{index}]"

    if not recipe.get("title"):
        errors.append(f"{prefix} missing title")

    start = recipe.get("source_start_line")
    end = recipe.get("source_end_line")
    if start and end and start > end:
        errors.append(f"{prefix} source_start_line > source_end_line")
    if start and start < segment_start_line:
        errors.append(f"{prefix} source_start_line below segment start")

    ingredients = recipe.get("ingredients", [])
    for j, ing in enumerate(ingredients):
        raw = ing.get("raw_text", "")
        if raw and raw not in segment_content:
            errors.append(f"{prefix} ingredients[{j}] raw_text not found in source")
        if not raw:
            errors.append(f"{prefix} ingredients[{j}] missing raw_text")

    instructions = recipe.get("instructions", [])
    for j, step in enumerate(instructions):
        text = step.get("text", "")
        if text and text not in segment_content:
            errors.append(f"{prefix} instructions[{j}] text not found in source")
        if not text:
            errors.append(f"{prefix} instructions[{j}] missing text")


def compute_fingerprint(recipe: dict[str, Any]) -> str:
    title = recipe.get("title", "").strip().lower()
    ingredients = "|".join(
        i.get("raw_text", "").strip().lower() for i in recipe.get("ingredients", [])
    )
    start = recipe.get("source_start_line", 0)
    raw = f"{title}|{ingredients}|{start}"
    return hashlib.sha256(raw.encode()).hexdigest()


def is_valid_json_schema(data: dict[str, Any]) -> bool:
    if "type" not in data:
        return False
    if data["type"] not in ("not_recipe", "recipe", "multiple_recipes", "insufficient_context", "error"):
        return False
    if data["type"] == "error" and "message" not in data:
        return False
    return True
