from unittest import TestCase

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.core.utils.pagination import MAX_OFFSET, slice_offset_page

# Mutation testing runs the same pure test in more than one executor.
PURE_TEST = settings(suppress_health_check=[HealthCheck.differing_executors])


class PaginationPropertyTest(TestCase):
    @PURE_TEST
    @given(
        rows=st.lists(st.integers(), max_size=40),
        limit=st.integers(min_value=1, max_value=10),
        start=st.integers(min_value=0, max_value=10),
    )
    def test_walking_pages_returns_each_remaining_row_once(
        self, rows: list[int], limit: int, start: int
    ) -> None:
        # The feed and search queries fetch limit + 1 rows to detect a next page.
        collected: list[int] = []
        offset = start
        while True:
            page, next_offset = slice_offset_page(
                rows[offset : offset + limit + 1], limit, offset
            )
            collected.extend(page)
            if next_offset is None:
                break
            # A non-advancing offset would repeat rows forever.
            self.assertGreater(next_offset, offset)
            offset = next_offset
        self.assertEqual(collected, rows[start:])

    @PURE_TEST
    @given(
        offset=st.integers(min_value=0, max_value=MAX_OFFSET),
        limit=st.integers(min_value=1, max_value=50),
    )
    def test_next_page_never_points_past_the_offset_cap(
        self, offset: int, limit: int
    ) -> None:
        rows = list(range(limit + 1))
        page, next_offset = slice_offset_page(rows, limit, offset)
        self.assertEqual(page, rows[:limit])
        if offset + limit > MAX_OFFSET:
            self.assertIsNone(next_offset)
        else:
            self.assertEqual(next_offset, offset + limit)
