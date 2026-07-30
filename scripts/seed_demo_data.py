"""Seed demo recipes into data/recipes_v2.db so the frontend has content."""
from datetime import datetime, timezone

from backend_v2.database import SessionLocal, init_db
from backend_v2.models import Book, SourceDocument, SourceSegment, ExtractionRun, Recipe, RecipeIngredient, RecipeStep, ReviewFlag

init_db()
session = SessionLocal()

book = Book(gutenberg_id=9999, title="The Virginia Housewife", author="Mary Randolph", subjects=["Cookery", "American"], source_url="", language="en")
session.add(book)
session.flush()

doc = SourceDocument(book_id=book.id, file_path="data/texts/virginia_housewife.txt", checksum="seed-demo-doc-001", line_count=500, status="completed")
session.add(doc)
session.flush()

seg = SourceSegment(source_document_id=doc.id, start_line=100, end_line=300, content="(simulated content)", checksum="seed-demo-seg-001", status="completed")
session.add(seg)
session.flush()

run = ExtractionRun(
    source_document_id=doc.id, provider="fake", model="demo-seed",
    prompt_version="v1", schema_version="v1", status="completed",
    started_at=datetime.now(timezone.utc), completed_at=datetime.now(timezone.utc),
    request_count=3, cost_estimate_usd=0.0,
)
session.add(run)
session.flush()

recipes_data = [
    {
        "title": "Gingerbread",
        "excerpt": "One quart of flour, one quarter of a pound of butter, four eggs, one cup of sugar...",
        "start_line": 120, "end_line": 135,
        "confidence": 0.92, "status": "approved",
        "ingredients": [
            (1, "1 quart flour", "1", "quart", "flour", "flour", None),
            (2, "1/4 lb butter", "1/4", "lb", "butter", "butter", None),
            (3, "4 eggs", "4", None, "eggs", "egg", None),
            (4, "1 cup sugar", "1", "cup", "sugar", "sugar", None),
            (5, "1 tbsp ginger", "1", "tbsp", "ginger", "ginger", None),
            (6, "1 cup molasses", "1", "cup", "molasses", "molasses", None),
            (7, "1 tsp cinnamon", "1", "tsp", "cinnamon", "cinnamon", None),
        ],
        "steps": [
            (1, "Mix the flour and spices together.", 120, 121),
            (2, "Cream the butter and sugar, then add the eggs.", 122, 123),
            (3, "Stir in the molasses gradually.", 124, 124),
            (4, "Combine wet and dry ingredients and beat well.", 125, 126),
            (5, "Pour into a greased pan and bake at 350F for 45 minutes.", 127, 135),
        ],
    },
    {
        "title": "Chicken Pudding",
        "excerpt": "Cut up a young chicken, season with pepper and salt, and put in a deep dish...",
        "start_line": 200, "end_line": 215,
        "confidence": 0.85, "status": "pending",
        "ingredients": [
            (1, "1 young chicken", "1", None, "young chicken", "chicken", "cut up"),
            (2, "pepper and salt", None, None, "pepper and salt", "pepper", None),
            (3, "1 quart milk", "1", "quart", "milk", "milk", None),
            (4, "4 eggs", "4", None, "eggs", "egg", None),
            (5, "flour for thickening", None, None, "flour", "flour", None),
            (6, "butter for greasing", None, None, "butter", "butter", None),
        ],
        "steps": [
            (1, "Cut up the chicken and season with pepper and salt.", 200, 202),
            (2, "Place in a deep buttered dish.", 203, 203),
            (3, "Beat the eggs with the milk and enough flour to make a thin batter.", 204, 206),
            (4, "Pour over the chicken and bake slowly until brown.", 207, 215),
        ],
    },
    {
        "title": "Tomato Soup",
        "excerpt": "Take a dozen large tomatoes, peel and slice them thin...",
        "start_line": 240, "end_line": 255,
        "confidence": 0.78, "status": "pending",
        "ingredients": [
            (1, "12 large tomatoes", "12", None, "large tomatoes", "tomato", "peeled and sliced"),
            (2, "1 onion sliced", "1", None, "onion", "onion", "sliced"),
            (3, "2 tbsp butter", "2", "tbsp", "butter", "butter", None),
            (4, "1 tsp salt", "1", "tsp", "salt", "salt", None),
            (5, "1/2 tsp pepper", "1/2", "tsp", "pepper", "pepper", None),
            (6, "1 cup stock", "1", "cup", "stock", "stock", None),
        ],
        "steps": [
            (1, "Peel and slice the tomatoes.", 240, 241),
            (2, "Saute the onion in butter until soft.", 242, 243),
            (3, "Add tomatoes, salt, pepper, and stock.", 244, 245),
            (4, "Simmer for 30 minutes, then strain through a sieve.", 246, 250),
            (5, "Return to heat, add a lump of butter, and serve hot.", 251, 255),
        ],
    },
]

recipes = []
for rd in recipes_data:
    recipe = Recipe(
        book_id=book.id, source_segment_id=seg.id, extraction_run_id=run.id,
        title=rd["title"], raw_source_excerpt=rd["excerpt"],
        source_start_line=rd["start_line"], source_end_line=rd["end_line"],
        confidence=rd["confidence"], review_status=rd["status"],
    )
    session.add(recipe)
    session.flush()
    recipes.append(recipe)

    for seq, raw, qty, unit, name, norm, prep in rd["ingredients"]:
        session.add(RecipeIngredient(
            recipe_id=recipe.id, sequence=seq, raw_text=raw,
            quantity=qty, unit=unit, ingredient_name=name,
            normalized_name=norm, preparation=prep,
        ))

    for seq, text, start, end in rd["steps"]:
        session.add(RecipeStep(
            recipe_id=recipe.id, sequence=seq, instruction_text=text,
            source_line_start=start, source_line_end=end,
        ))

session.flush()

# Add a review flag on the first recipe (gingerbread) that was already resolved
session.add(ReviewFlag(
    recipe_id=recipes[0].id, flag_type="missing_ingredient",
    details={"note": "Recipe does not mention baking soda"}, resolved=True,
))

# Add an unresolved flag on the second recipe (chicken pudding)
session.add(ReviewFlag(
    recipe_id=recipes[1].id, flag_type="unclear_instruction",
    details={"note": "Bake until brown — no temperature given"}, resolved=False,
))

print(f"Seeded: Book #{book.id}, Doc #{doc.id}, Seg #{seg.id}, Run #{run.id}")
for r in recipes:
    print(f"  Recipe #{r.id}: {r.title} ({r.review_status})")

session.commit()
session.close()
