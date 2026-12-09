import tempfile
import unittest
from pathlib import Path

from eco_government_search_index import GovernmentSearchIndex


class GovernmentSearchIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary_directory.name) / "search.sqlite"
        self.index = GovernmentSearchIndex(self.database)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_validated_listings_are_searchable_and_ranked(self) -> None:
        self.index.upsert(
            "housing-support",
            "Emergency housing support",
            "Apply for temporary accommodation and rental assistance.",
            "Housing",
            "service",
            "https://services.gov.example/housing",
            "Residents in urgent need",
        )
        self.index.upsert(
            "housing-guide",
            "Housing application guide",
            "A guide to documents for a public housing application.",
            "Publications",
            "resource",
            "https://resources.gov.example/housing-guide",
        )

        results = self.index.search("emergency housing support")

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].listing.identifier, "housing-support")
        self.assertLessEqual(results[0].score, results[1].score)
        self.assertEqual(results[0].listing.kind, "service")
        self.assertEqual(self.index.search("   "), [])

    def test_upsert_refreshes_fts_and_remove_clears_search_results(self) -> None:
        self.index.upsert(
            "permit-info",
            "Building permit",
            "Learn about permit applications.",
            "Permits",
            "resource",
            "https://services.gov.example/permits",
        )
        self.index.upsert(
            "permit-info",
            "Waste collection schedule",
            "Check local collection dates.",
            "Waste",
            "service",
            "https://services.gov.example/waste",
        )

        self.assertEqual(self.index.search("building"), [])
        self.assertEqual(self.index.search("collection")[0].listing.title, "Waste collection schedule")
        self.assertTrue(self.index.remove("permit-info"))
        self.assertFalse(self.index.remove("permit-info"))
        self.assertEqual(self.index.search("collection"), [])

    def test_rejects_invalid_public_listing_data_and_search_limits(self) -> None:
        with self.assertRaises(ValueError):
            self.index.upsert(
                "insecure",
                "Public service",
                "Description",
                "Services",
                "service",
                "http://services.gov.example/apply",
            )
        with self.assertRaises(ValueError):
            self.index.upsert(
                "credentials",
                "Public service",
                "Description",
                "Services",
                "service",
                "https://user:pass@services.gov.example/apply",
            )
        with self.assertRaises(ValueError):
            self.index.upsert(
                "unknown-kind",
                "Public service",
                "Description",
                "Services",
                "case",
                "https://services.gov.example/apply",
            )
        with self.assertRaises(ValueError):
            self.index.search("benefit", limit=0)

    def test_in_memory_database_stays_open_across_connections(self) -> None:
        index = GovernmentSearchIndex(":memory:")
        index.upsert(
            "tax-credit",
            "Energy tax credit",
            "Apply for a home energy improvement credit.",
            "Tax",
            "service",
            "https://services.gov.example/energy-credit",
        )
        self.assertEqual(index.search("energy")[0].listing.identifier, "tax-credit")


if __name__ == "__main__":
    unittest.main()
