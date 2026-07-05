"""Linear hashing implementation used in the EDA II practical work.

The structure simulates disk pages in main memory. Every page read or write
increments the `page_accesses` counter, which is the cost metric used by the
experiments.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable


@dataclass
class Page:
    """A primary or overflow page."""

    records: list[int] = field(default_factory=list)

    def has_space(self, capacity: int) -> bool:
        return len(self.records) < capacity


@dataclass
class SearchResult:
    found: bool
    page_accesses: int


class LinearHash:
    """Linear hash table with page overflow chains and controlled splitting."""

    def __init__(self, page_capacity: int, alpha_max: float, initial_buckets: int = 2):
        if page_capacity <= 0:
            raise ValueError("page_capacity must be positive")
        if not 0 < alpha_max < 1:
            raise ValueError("alpha_max must be in (0, 1)")
        if initial_buckets <= 0 or initial_buckets & (initial_buckets - 1) != 0:
            raise ValueError("initial_buckets must be a positive power of two")

        self.page_capacity = page_capacity
        self.alpha_max = alpha_max
        self.base = initial_buckets
        self.split_pointer = 0
        self.buckets: list[list[Page]] = [[Page()] for _ in range(initial_buckets)]
        self.total_records = 0
        self.page_accesses = 0
        self.split_count = 0

    @property
    def primary_pages(self) -> int:
        return len(self.buckets)

    @property
    def overflow_pages(self) -> int:
        return sum(max(0, len(chain) - 1) for chain in self.buckets)

    @property
    def total_pages(self) -> int:
        return sum(len(chain) for chain in self.buckets)

    @property
    def load_factor(self) -> float:
        """Assignment load factor, counting primary and overflow pages."""

        return self.total_records / (self.total_pages * self.page_capacity)

    @property
    def space_utilization(self) -> float:
        return self.load_factor

    @property
    def overflow_percentage(self) -> float:
        if self.total_pages == 0:
            return 0.0
        return 100.0 * self.overflow_pages / self.total_pages

    def overflow_chain_lengths(self) -> list[int]:
        """Return the number of overflow pages attached to each primary page."""

        return [max(0, len(chain) - 1) for chain in self.buckets]

    def overflow_chain_length_distribution(self) -> dict[int, int]:
        """Count buckets by overflow-chain length."""

        return dict(sorted(Counter(self.overflow_chain_lengths()).items()))

    def reset_access_counter(self) -> None:
        self.page_accesses = 0

    def _access_page(self) -> None:
        self.page_accesses += 1

    def _bucket_index(self, key: int) -> int:
        index = key % self.base
        if index < self.split_pointer:
            index = key % (2 * self.base)
        return index

    def insert(self, key: int) -> bool:
        """Insert a key and return False when it already exists."""

        index = self._bucket_index(key)
        chain = self.buckets[index]
        first_page_with_space: Page | None = None

        for page in chain:
            self._access_page()
            if key in page.records:
                return False
            if first_page_with_space is None and page.has_space(self.page_capacity):
                first_page_with_space = page

        if first_page_with_space is None:
            first_page_with_space = Page()
            chain.append(first_page_with_space)

        first_page_with_space.records.append(key)
        self.total_records += 1
        self._access_page()

        while self.load_factor > self.alpha_max:
            self._split_next_bucket()
        return True

    def search(self, key: int) -> SearchResult:
        """Search a key and report the page accesses used by this operation."""

        before = self.page_accesses
        index = self._bucket_index(key)
        for page in self.buckets[index]:
            self._access_page()
            if key in page.records:
                return SearchResult(True, self.page_accesses - before)
        return SearchResult(False, self.page_accesses - before)

    def validate(self, keys: Iterable[int]) -> None:
        """Check basic invariants and membership for a known key collection."""

        key_set = set(keys)
        stored: list[int] = []
        for chain in self.buckets:
            if not chain:
                raise AssertionError("each bucket must have one primary page")
            for page in chain:
                if len(page.records) > self.page_capacity:
                    raise AssertionError("page capacity exceeded")
                stored.extend(page.records)

        if len(stored) != self.total_records:
            raise AssertionError("record counter does not match stored keys")
        if set(stored) != key_set:
            raise AssertionError("stored keys differ from expected keys")
        if len(stored) != len(set(stored)):
            raise AssertionError("duplicate key stored in the table")

    def _split_next_bucket(self) -> None:
        old_index = self.split_pointer
        new_index = self.base + self.split_pointer
        old_chain = self.buckets[old_index]

        records: list[int] = []
        for page in old_chain:
            self._access_page()
            records.extend(page.records)

        self.buckets.append([Page()])
        old_records: list[int] = []
        new_records: list[int] = []
        modulus = 2 * self.base

        for key in records:
            if key % modulus == new_index:
                new_records.append(key)
            else:
                old_records.append(key)

        self.buckets[old_index] = self._pack_records(old_records)
        self.buckets[new_index] = self._pack_records(new_records)

        for chain in (self.buckets[old_index], self.buckets[new_index]):
            for _page in chain:
                self._access_page()

        self.split_pointer += 1
        self.split_count += 1
        if self.split_pointer == self.base:
            self.split_pointer = 0
            self.base *= 2

    def _pack_records(self, records: list[int]) -> list[Page]:
        pages = [Page()]
        for key in records:
            if not pages[-1].has_space(self.page_capacity):
                pages.append(Page())
            pages[-1].records.append(key)
        return pages
