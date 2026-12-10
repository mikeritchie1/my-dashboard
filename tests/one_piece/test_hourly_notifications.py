from __future__ import annotations

import sys
import unittest
from unittest.mock import patch
from pathlib import Path


REPO_DIR = Path(__file__).resolve().parents[2]
sys.path.append(str(REPO_DIR / "services" / "one_piece"))

from notify_new_cards import diff_rows, filter_alert_additions
from one_piece_missing import is_don_title, match_knightly, normalize_card_number, searched_card_number, missing_card_numbers
from scrape_collection import normalize_set_code, scrape_collection


class HourlyNotificationTests(unittest.TestCase):
    def test_only_new_op17_and_op18_cards_strictly_under_r100_are_alerted(self) -> None:
        rows = [
            {"card_number": "OP17-001", "price": "99.99"},
            {"card_number": "OP18-001", "price": "50"},
            {"card_number": "ST01-001", "price": "20"},
            {"card_number": "OP17-002", "price": "100"},
            {"card_number": "OP17-003", "price": "unknown"},
            {"card_number": "DON!!", "title": "Monkey D. Luffy DON!! Card", "price": "45"},
            {"card_number": "", "title": "Special DON Card", "price": "25"},
            {"card_number": "", "title": "London promo", "price": "10"},
        ]

        self.assertEqual(
            ["OP17-001", "OP18-001"],
            [row["card_number"] for row in filter_alert_additions(rows)],
        )

    def test_other_sets_are_excluded_from_standalone_alerts(self) -> None:
        rows = [{"card_number": code, "price": "20"} for code in ("OP16-001", "EB03-001", "OP19-001")]
        self.assertEqual([], filter_alert_additions(rows))

    def test_custom_price_ceiling_is_strict(self) -> None:
        rows = [
            {"card_number": "OP17-001", "price": "99.99"},
            {"card_number": "OP18-001", "price": "50"},
            {"card_number": "OP17-002", "price": "100"},
            {"card_number": "OP17-003", "price": "unknown"},
        ]

        self.assertEqual(
            ["OP17-001", "OP18-001"],
            [row["card_number"] for row in filter_alert_additions(rows, 100)],
        )

    def test_price_updates_and_removals_are_not_additions(self) -> None:
        previous = [
            {"card_number": "OP17-001", "store": "Shop", "url": "one", "price": "120"},
            {"card_number": "OP18-001", "store": "Shop", "url": "removed", "price": "20"},
        ]
        today = [
            {"card_number": "OP17-001", "store": "Shop", "url": "one", "price": "90"},
            {"card_number": "OP17-002", "store": "Shop", "url": "two", "price": "80"},
        ]

        additions, _changes = diff_rows(today, previous)
        self.assertEqual(["OP17-002"], [row["card_number"] for row in additions])

    def test_existing_and_new_sets_are_supported_workbook_card_numbers(self) -> None:
        for code in ("16", "17", "18"):
            with self.subTest(set_code=code):
                self.assertEqual(f"OP{code}-001", normalize_card_number(f"OP{code}-1"))
                self.assertEqual(f"OP{code}-123", normalize_card_number(f"OP-{code}-123"))
                self.assertEqual(f"OP{code}", normalize_set_code(f"OP{code}"))

    def test_op18_collection_is_searched_and_matches_store_listings(self) -> None:
        rows = [
            {1: "Card", 2: "OP18"},
            {2: "1/2"}, {}, {}, {}, {},
            {1: "1", 2: "1"},
            {1: "2", 2: ""},
            {1: "3", 2: "-"},
        ]
        with patch("scrape_collection.resolve_workbook_path", return_value=Path("cards.xlsx")), patch(
            "scrape_collection.load_sheet_rows", return_value=rows
        ):
            collection = scrape_collection()
        self.assertEqual(2, collection["sets"]["OP18"]["total_cards"])
        with patch("one_piece_missing.resolve_workbook_path", return_value=Path("cards.xlsx")), patch(
            "one_piece_missing.load_sheet_rows", return_value=[]
        ), patch("one_piece_missing._load_json_dict", return_value=collection):
            missing = missing_card_numbers()
        self.assertEqual({"OP18-002"}, missing)
        matches = match_knightly(missing, [{
            "title": "Nami OP18-002", "body_html": "", "handle": "nami-op18-002",
            "variants": [{"available": True, "price": "75", "title": "Near Mint"}],
            "images": [],
        }])
        self.assertEqual(["OP18-002"], [row["card_number"] for row in matches])
        self.assertEqual(matches, filter_alert_additions(matches))

    def test_don_titles_are_searched_without_being_in_the_workbook(self) -> None:
        self.assertTrue(is_don_title("Nami DON!! Card"))
        self.assertTrue(is_don_title("Special Don Card"))
        self.assertFalse(is_don_title("London promo"))
        self.assertFalse(is_don_title("Don't Worry!! I'm Here!!"))
        self.assertFalse(is_don_title("Don Accino"))
        self.assertEqual("DON!!", searched_card_number(None, "Nami DON!! Card", set()))

    def test_store_matcher_scrapes_don_card_without_workbook_entry(self) -> None:
        products = [{
            "title": "Monkey D. Luffy DON!! Card",
            "body_html": "",
            "handle": "luffy-don-card",
            "variants": [{"available": True, "price": "75", "title": "Near Mint"}],
            "images": [],
        }]

        matches = match_knightly(set(), products)
        self.assertEqual(1, len(matches))
        self.assertEqual("DON!!", matches[0]["card_number"])


if __name__ == "__main__":
    unittest.main()
