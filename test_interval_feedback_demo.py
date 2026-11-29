"""Regression tests for the interval validator."""

import unittest

from interval_feedback_demo import validate_interval, overlaps


class ValidateIntervalTests(unittest.TestCase):
    def test_ordinary_interval(self):
        self.assertEqual(validate_interval(0, 5), (0, 5))

    def test_negative_boundaries(self):
        self.assertEqual(validate_interval(-9, -2), (-9, -2))

    def test_fractional_boundaries(self):
        self.assertEqual(validate_interval(0.25, 0.75), (0.25, 0.75))

    def test_equal_boundaries_raise(self):
        with self.assertRaises(ValueError):
            validate_interval(3, 3)

    def test_reversed_boundaries_raise(self):
        with self.assertRaises(ValueError):
            validate_interval(6, 3)


class OverlapsTests(unittest.TestCase):
    def test_partially_overlapping_forward(self):
        self.assertTrue(overlaps((0, 4), (2, 6)))

    def test_partially_overlapping_reverse(self):
        self.assertTrue(overlaps((2, 6), (0, 4)))

    def test_nested_forward(self):
        self.assertTrue(overlaps((0, 10), (3, 5)))

    def test_nested_reverse(self):
        self.assertTrue(overlaps((3, 5), (0, 10)))

    def test_separated_by_gap_forward(self):
        self.assertFalse(overlaps((0, 2), (4, 6)))

    def test_separated_by_gap_reverse(self):
        self.assertFalse(overlaps((4, 6), (0, 2)))

    def test_identical_intervals(self):
        self.assertTrue(overlaps((0, 3), (0, 3)))

    def test_touching_boundary_forward(self):
        self.assertFalse(overlaps((0, 3), (3, 6)))

    def test_touching_boundary_reverse(self):
        self.assertFalse(overlaps((3, 6), (0, 3)))


if __name__ == "__main__":
    unittest.main()
