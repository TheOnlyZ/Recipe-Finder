from extractor.validator import compute_fingerprint, is_valid_json_schema, validate_extraction


def test_validate_not_recipe_returns_no_errors():
    extraction = {"type": "not_recipe", "reason": "menu"}
    errors = validate_extraction(extraction, "source text", 1)
    assert errors == []


def test_validate_recipe_missing_title():
    extraction = {
        "type": "recipe",
        "ingredients": [{"raw_text": "flour"}],
        "instructions": [{"text": "Mix."}],
        "source_start_line": 5,
        "source_end_line": 10,
    }
    errors = validate_extraction(extraction, "flour\nMix.", 1)
    title_errors = [e for e in errors if "missing title" in e]
    assert len(title_errors) > 0


def test_validate_ingredient_grounding():
    extraction = {
        "type": "recipe",
        "title": "Bread",
        "ingredients": [{"raw_text": "nonexistent ingredient"}],
        "instructions": [{"text": "Mix."}],
        "source_start_line": 5,
        "source_end_line": 10,
    }
    errors = validate_extraction(extraction, "flour\nMix.", 1)
    grounding_errors = [e for e in errors if "not found in source" in e]
    assert len(grounding_errors) > 0


def test_is_valid_json_schema_accepts_known_types():
    assert is_valid_json_schema({"type": "recipe"})
    assert is_valid_json_schema({"type": "not_recipe", "reason": "menu"})
    assert is_valid_json_schema({"type": "multiple_recipes", "recipes": []})
    assert is_valid_json_schema({"type": "insufficient_context", "requested_lines": []})
    assert is_valid_json_schema({"type": "error", "message": "fail"})
    assert not is_valid_json_schema({"type": "unknown"})
    assert not is_valid_json_schema({"wrong": "key"})


def test_validate_error_type_returns_no_errors():
    extraction = {"type": "error", "message": "LLM call failed"}
    errors = validate_extraction(extraction, "source text", 1)
    assert errors == []


def test_compute_fingerprint_is_deterministic():
    r1 = {"title": "Bread", "ingredients": [{"raw_text": "flour"}], "source_start_line": 10}
    r2 = {"title": "Bread", "ingredients": [{"raw_text": "flour"}], "source_start_line": 10}
    assert compute_fingerprint(r1) == compute_fingerprint(r2)
