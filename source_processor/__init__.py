"""source_processor — deterministic Gutenberg text preparation.

Responsibilities:
- Clean Gutenberg license boilerplate from raw text.
- Preserve exact original wording with stable line numbering.
- Divide books into manageable overlapping excerpts for LLM processing.

This module should never attempt to understand recipes.
"""
