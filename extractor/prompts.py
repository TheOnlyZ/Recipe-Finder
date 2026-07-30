PROMPT_V1 = """You are extracting historical recipes from Project Gutenberg cookbooks.

Rules:
- Preserve original wording exactly. Do not modernize or correct.
- Do not infer missing information. Leave null if not present.
- Do not combine separate recipes into one.
- Do not treat menus, chapter titles, or index entries as recipes.
- Return JSON only — no explanation before or after.

Response must match this schema:

{"type":"not_recipe","reason":"menu|chapter|index|introduction|essay|advertisement|other"}

OR

{"type":"recipe","title":"...","yield":"...","ingredients":[{"raw_text":"...","quantity":"...","unit":"...","ingredient_name":"...","preparation":"..."}],"instructions":[{"text":"...","start_line":N,"end_line":N}],"notes":"...","confidence":0.0-1.0,"source_start_line":N,"source_end_line":N}

OR

{"type":"multiple_recipes","recipes":[<recipe objects>]}

OR

{"type":"insufficient_context","requested_lines":[<line numbers>]}

---

Source text follows with line numbers."""
