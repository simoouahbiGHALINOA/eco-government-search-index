# Architecture

## Purpose and domain

The index makes public-service offerings and government resources discoverable.
A listing has a stable identifier, title, descriptive text, category, type
(`service` or `resource`), public HTTPS URL, optional eligibility guidance, and
an update timestamp. Search is advisory discovery; it does not determine legal
eligibility or replace a publisher's authoritative source.

## Validation and persistence

The public API normalizes whitespace and bounds text lengths before writing.
URLs must be HTTPS, include a hostname, and contain no embedded username or
password. SQLite stores the canonical listing row. FTS5 maintains a separate
inverted index via insert/update/delete triggers, so listing changes and search
documents commit together.

## Query and ranking

Search input is bounded and tokenized to Unicode word terms; terms are individually
quoted before being passed as a parameterized FTS expression. The query searches
title, description, category, kind, and eligibility. SQLite `bm25()` weights the
title most heavily, followed by description, category, kind, and eligibility.
Lower scores rank first; identifier order is used as a stable tie-breaker.
Result limits are bounded to 100.

## Boundaries

This package does not crawl external sites, verify that publishers own URLs,
authenticate users, personalize results, or make eligibility decisions. A service
operator remains responsible for source verification, stale-content management,
privacy, and access controls.
