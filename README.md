# Smart Study Assistant

A Python / Streamlit app that turns study notes into flashcards (using spaCy) and
schedules reviews with the SM-2 spaced repetition algorithm. Progress is stored in
SQLite and shown on an interactive dashboard.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm
streamlit run app.py
```

Optional demo data (two decks and 30 days of simulated review history):

```bash
python scripts/seed_demo_data.py --db demo.db
SSA_DB_PATH=demo.db streamlit run app.py     # Windows PowerShell: $env:SSA_DB_PATH="demo.db"
```

## Run the tests

```bash
pytest --cov=core --cov=database --cov-report=term-missing
```

## Project layout

| Path | Purpose |
|------|---------|
| `app.py` | Streamlit entry point and sidebar navigation |
| `ui/` | One module per page: home, decks, generate, review, dashboard, settings |
| `core/scheduler.py` | Pure SM-2 scheduling functions |
| `core/generator.py` | spaCy flashcard generator (definition, term/colon and cloze rules) |
| `core/io_utils.py` | CSV / JSON import and export with validation |
| `core/stats.py` | pandas calculations for the dashboard |
| `database/models.py` | SQLAlchemy models (Deck, Card, ReviewLog, Setting) |
| `database/repository.py` | All database queries and the review queue |
| `sample_notes/` | Example notes to try the generator |
| `scripts/seed_demo_data.py` | Builds demo decks and simulated history |
| `tests/` | pytest suite (56 tests) |
