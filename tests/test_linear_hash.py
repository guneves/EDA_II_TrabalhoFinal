from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from linear_hash import LinearHash


class LinearHashTests(unittest.TestCase):
    def test_insert_search_and_duplicate_key(self) -> None:
        table = LinearHash(page_capacity=4, alpha_max=0.75)

        self.assertTrue(table.insert(42))
        self.assertFalse(table.insert(42))
        self.assertEqual(table.total_records, 1)

        found = table.search(42)
        missing = table.search(99)
        self.assertTrue(found.found)
        self.assertGreater(found.page_accesses, 0)
        self.assertFalse(missing.found)
        self.assertGreater(missing.page_accesses, 0)
        table.validate([42])

    def test_splits_preserve_all_records(self) -> None:
        table = LinearHash(page_capacity=2, alpha_max=0.60)
        keys = list(range(40))

        for key in keys:
            self.assertTrue(table.insert(key))

        self.assertGreater(table.split_count, 0)
        self.assertGreater(table.primary_pages, 2)
        table.validate(keys)

        for key in keys:
            self.assertTrue(table.search(key).found)
        self.assertFalse(table.search(10_000).found)

    def test_load_factor_counts_primary_and_overflow_pages(self) -> None:
        table = LinearHash(page_capacity=2, alpha_max=0.99)

        for key in (0, 2, 4):
            self.assertTrue(table.insert(key))

        self.assertEqual(table.primary_pages, 2)
        self.assertEqual(table.overflow_pages, 1)
        self.assertEqual(table.total_pages, 3)
        self.assertAlmostEqual(table.load_factor, 3 / (3 * 2))

    def test_many_collisions_create_searchable_overflow_chain(self) -> None:
        table = LinearHash(page_capacity=2, alpha_max=0.99, initial_buckets=8)
        keys = [8 * index for index in range(12)]

        for key in keys:
            self.assertTrue(table.insert(key))

        self.assertGreaterEqual(table.overflow_pages, 5)
        self.assertGreaterEqual(table.overflow_chain_lengths()[0], 5)
        self.assertEqual(table.overflow_chain_length_distribution()[5], 1)

        for key in keys:
            self.assertTrue(table.search(key).found)
        self.assertFalse(table.search(8 * 1000).found)
        table.validate(keys)

    def test_multiple_complete_split_cycles_preserve_records(self) -> None:
        table = LinearHash(page_capacity=2, alpha_max=0.60)
        keys = list(range(160))

        for key in keys:
            self.assertTrue(table.insert(key))

        self.assertGreaterEqual(table.base, 128)
        self.assertGreaterEqual(table.split_count, 2 + 4 + 8 + 16 + 32)
        table.validate(keys)

        for key in keys:
            self.assertTrue(table.search(key).found)

    def test_missing_keys_remain_absent_after_splits(self) -> None:
        table = LinearHash(page_capacity=3, alpha_max=0.70)
        keys = [key * 5 + 1 for key in range(90)]
        missing = [key * 5 + 2 for key in range(90)]

        for key in keys:
            self.assertTrue(table.insert(key))

        self.assertGreater(table.split_count, 0)
        table.validate(keys)
        for key in missing:
            result = table.search(key)
            self.assertFalse(result.found)
            self.assertGreater(result.page_accesses, 0)

    def test_duplicate_after_splits_is_not_inserted_twice(self) -> None:
        table = LinearHash(page_capacity=2, alpha_max=0.65)
        keys = list(range(50))

        for key in keys:
            self.assertTrue(table.insert(key))

        split_count = table.split_count
        total_records = table.total_records
        self.assertFalse(table.insert(17))
        self.assertEqual(table.total_records, total_records)
        self.assertEqual(table.split_count, split_count)
        table.validate(keys)


if __name__ == "__main__":
    unittest.main()
