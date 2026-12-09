"""Command-line tools for the government service and resource index."""

import argparse
import json
from dataclasses import asdict

from . import GovernmentSearchIndex


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("init", help="create the SQLite search index").add_argument("database")

    add = commands.add_parser("upsert", help="add or replace a public service/resource")
    add.add_argument("database")
    add.add_argument("--id", required=True, dest="identifier")
    add.add_argument("--title", required=True)
    add.add_argument("--description", required=True)
    add.add_argument("--category", required=True)
    add.add_argument("--kind", choices=("service", "resource"), required=True)
    add.add_argument("--url", required=True)
    add.add_argument("--eligibility", default="")

    search = commands.add_parser("search", help="search and rank indexed listings")
    search.add_argument("database")
    search.add_argument("query", nargs="+")
    search.add_argument("--limit", type=int, default=20)

    remove = commands.add_parser("remove", help="remove a listing by identifier")
    remove.add_argument("database")
    remove.add_argument("identifier")
    return parser


def main() -> None:
    arguments = _parser().parse_args()
    index = GovernmentSearchIndex(arguments.database)
    if arguments.command == "init":
        print(json.dumps({"database": arguments.database, "initialized": True}))
    elif arguments.command == "upsert":
        listing = index.upsert(
            arguments.identifier,
            arguments.title,
            arguments.description,
            arguments.category,
            arguments.kind,
            arguments.url,
            arguments.eligibility,
        )
        print(json.dumps(asdict(listing), ensure_ascii=False))
    elif arguments.command == "search":
        results = index.search(" ".join(arguments.query), arguments.limit)
        print(
            json.dumps(
                [
                    {"listing": asdict(result.listing), "score": result.score}
                    for result in results
                ],
                ensure_ascii=False,
            )
        )
    else:
        print(json.dumps({"removed": index.remove(arguments.identifier)}))


if __name__ == "__main__":
    main()
