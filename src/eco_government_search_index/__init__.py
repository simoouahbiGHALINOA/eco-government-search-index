"""Validated SQLite full-text search for public services and resources."""

from __future__ import annotations

import re
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from urllib.parse import urlsplit

_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_TEXT_LENGTH = 20_000
_MAX_QUERY_LENGTH = 500
_MAX_RESULTS = 100


@dataclass(frozen=True)
class PublicListing:
    """Validated public service or resource stored in the searchable catalogue."""

    identifier: str
    title: str
    description: str
    category: str
    kind: str
    url: str
    eligibility: str
    updated_at: str


@dataclass(frozen=True)
class SearchResult:
    """A matching listing and its SQLite BM25 relevance score (lower is better)."""

    listing: PublicListing
    score: float


def _text(value: str, field: str, *, required: bool = True) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    normalized = " ".join(value.split())
    if required and not normalized:
        raise ValueError(f"{field} is required")
    if len(normalized) > _MAX_TEXT_LENGTH:
        raise ValueError(f"{field} must not exceed {_MAX_TEXT_LENGTH} characters")
    return normalized


def _validate_listing(
    identifier: str,
    title: str,
    description: str,
    category: str,
    kind: str,
    url: str,
    eligibility: str,
    updated_at: str | None,
) -> PublicListing:
    identifier = _text(identifier, "identifier")
    if len(identifier) > 128:
        raise ValueError("identifier must not exceed 128 characters")
    title = _text(title, "title")
    description = _text(description, "description")
    category = _text(category, "category")
    eligibility = _text(eligibility, "eligibility", required=False)
    if kind not in {"service", "resource"}:
        raise ValueError("kind must be 'service' or 'resource'")
    url = _text(url, "url")
    try:
        parsed_url = urlsplit(url)
        hostname = parsed_url.hostname
        _ = parsed_url.port
    except ValueError as error:
        raise ValueError("url must be a valid public HTTPS URL") from error
    if (
        parsed_url.scheme.lower() != "https"
        or not hostname
        or parsed_url.username is not None
        or parsed_url.password is not None
        or any(character.isspace() for character in url)
    ):
        raise ValueError("url must be a valid public HTTPS URL without embedded credentials")
    if updated_at is None:
        timestamp = datetime.now(timezone.utc)
    else:
        try:
            timestamp = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        except (AttributeError, ValueError) as error:
            raise ValueError("updated_at must be an ISO-8601 timestamp with timezone") from error
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("updated_at must include a timezone")
        timestamp = timestamp.astimezone(timezone.utc)
    return PublicListing(
        identifier,
        title,
        description,
        category,
        kind,
        url,
        eligibility,
        timestamp.isoformat(timespec="microseconds").replace("+00:00", "Z"),
    )


class GovernmentSearchIndex:
    """Store and rank government service/resource listings using SQLite FTS5."""

    def __init__(self, database: str | Path) -> None:
        self._anchor: sqlite3.Connection | None = None
        self.database = str(database)
        if self.database == ":memory:":
            self.database = f"file:government-search-{uuid.uuid4().hex}?mode=memory&cache=shared"
            self._anchor = sqlite3.connect(self.database, uri=True)
        else:
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(
            self.database, timeout=10, uri=self.database.startswith("file:")
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS public_listings (
                    row_id INTEGER PRIMARY KEY,
                    identifier TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    category TEXT NOT NULL,
                    kind TEXT NOT NULL CHECK (kind IN ('service', 'resource')),
                    url TEXT NOT NULL,
                    eligibility TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS listings_fts USING fts5(
                    identifier UNINDEXED, title, description, category, kind, eligibility,
                    tokenize='unicode61 remove_diacritics 2'
                )
                """
            )
            connection.executescript(
                """
                CREATE TRIGGER IF NOT EXISTS public_listings_ai AFTER INSERT ON public_listings
                BEGIN
                    INSERT INTO listings_fts(rowid, identifier, title, description, category,
                                             kind, eligibility)
                    VALUES (new.row_id, new.identifier, new.title, new.description,
                            new.category, new.kind, new.eligibility);
                END;
                CREATE TRIGGER IF NOT EXISTS public_listings_ad AFTER DELETE ON public_listings
                BEGIN
                    DELETE FROM listings_fts WHERE rowid = old.row_id;
                END;
                CREATE TRIGGER IF NOT EXISTS public_listings_au AFTER UPDATE ON public_listings
                BEGIN
                    DELETE FROM listings_fts WHERE rowid = old.row_id;
                    INSERT INTO listings_fts(rowid, identifier, title, description, category,
                                             kind, eligibility)
                    VALUES (new.row_id, new.identifier, new.title, new.description,
                            new.category, new.kind, new.eligibility);
                END;
                """
            )
            connection.commit()

    def upsert(
        self,
        identifier: str,
        title: str,
        description: str,
        category: str,
        kind: str,
        url: str,
        eligibility: str = "",
        updated_at: str | None = None,
    ) -> PublicListing:
        """Insert or replace a validated service/resource listing by stable identifier."""
        listing = _validate_listing(
            identifier, title, description, category, kind, url, eligibility, updated_at
        )
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO public_listings
                    (identifier, title, description, category, kind, url, eligibility, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(identifier) DO UPDATE SET
                    title = excluded.title,
                    description = excluded.description,
                    category = excluded.category,
                    kind = excluded.kind,
                    url = excluded.url,
                    eligibility = excluded.eligibility,
                    updated_at = excluded.updated_at
                """,
                (
                    listing.identifier,
                    listing.title,
                    listing.description,
                    listing.category,
                    listing.kind,
                    listing.url,
                    listing.eligibility,
                    listing.updated_at,
                ),
            )
            connection.commit()
        return listing

    def remove(self, identifier: str) -> bool:
        """Remove a listing from the current search catalogue; return whether it existed."""
        identifier = _text(identifier, "identifier")
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM public_listings WHERE identifier = ?", (identifier,)
            )
            connection.commit()
        return cursor.rowcount > 0

    def search(self, query: str, limit: int = 20) -> list[SearchResult]:
        """Search all indexed fields using weighted BM25 ranking and stable tie-breaking."""
        query = _text(query, "query", required=False)
        if len(query) > _MAX_QUERY_LENGTH:
            raise ValueError(f"query must not exceed {_MAX_QUERY_LENGTH} characters")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= _MAX_RESULTS:
            raise ValueError(f"limit must be between 1 and {_MAX_RESULTS}")
        if not query:
            return []
        terms = _TOKEN.findall(query)
        if not terms:
            return []
        match_expression = " OR ".join(f'"{term.replace(chr(34), chr(34) * 2)}"' for term in terms)
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT p.identifier, p.title, p.description, p.category, p.kind, p.url,
                       p.eligibility, p.updated_at,
                       bm25(listings_fts, 8.0, 3.0, 2.0, 1.5, 1.0) AS score
                FROM listings_fts AS f
                JOIN public_listings AS p ON p.row_id = f.rowid
                WHERE listings_fts MATCH ?
                ORDER BY score ASC, p.identifier COLLATE NOCASE ASC
                LIMIT ?
                """,
                (match_expression, limit),
            ).fetchall()
        return [
            SearchResult(
                PublicListing(
                    row["identifier"],
                    row["title"],
                    row["description"],
                    row["category"],
                    row["kind"],
                    row["url"],
                    row["eligibility"],
                    row["updated_at"],
                ),
                row["score"],
            )
            for row in rows
        ]


__all__ = ["GovernmentSearchIndex", "PublicListing", "SearchResult"]
