# eco-government-search-index

A local catalogue and full-text search engine for validated government services
and public resources. SQLite FTS5 indexes public-facing listing content and
weighted BM25 ranking returns the most relevant matches.

## Features

- Indexes service/resource title, description, category, type, and eligibility.
- Requires stable identifiers, bounded text, supported listing types, and valid
  HTTPS URLs without embedded credentials.
- Uses parameterized SQL, FTS5 token quoting, deterministic tie-breaking, and a
  bounded result count.
- Supports updating and removing listings while keeping the FTS index in sync.

## Install

Python 3.11 or newer with SQLite FTS5 support is required.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e '.[dev]'
```

## CLI

```powershell
eco-government-search-index init data\services.sqlite
eco-government-search-index upsert data\services.sqlite `
  --id housing-support --title "Emergency housing support" `
  --description "Apply for temporary accommodation and rental assistance." `
  --category Housing --kind service --url https://services.gov.example/housing `
  --eligibility "Residents in urgent need"
eco-government-search-index search data\services.sqlite emergency housing --limit 10
eco-government-search-index remove data\services.sqlite housing-support
```

The same commands are available with `python -m eco_government_search_index`.
Search results are emitted as JSON and include an FTS5 BM25 score (lower is better).

## Python API

```python
from eco_government_search_index import GovernmentSearchIndex

index = GovernmentSearchIndex("data/services.sqlite")
index.upsert(
    "housing-support",
    "Emergency housing support",
    "Apply for temporary accommodation and rental assistance.",
    "Housing",
    "service",
    "https://services.gov.example/housing",
    "Residents in urgent need",
)
for result in index.search("emergency housing"):
    print(result.listing.title, result.score)
```

## Development

```powershell
python -m unittest discover -s tests -v
ruff check .
python -m compileall -q src tests
python -m pip wheel --no-deps --no-build-isolation . -w dist
```

See [architecture](docs/architecture.md) for indexing, validation, and ranking
details. The [project site](https://simoouahbighalinoa.github.io/eco-government-search-index/)
is published from `main` / `docs`.

## Boundaries

The index is a local discovery component, not an authoritative eligibility
decision system. Listing publishers are responsible for content accuracy, and
applications should provide their own access control, privacy, and update policy.
