"""Regression tests for the interval validator."""

import unittest

from interval_feedback_demo import validate_interval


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


if __name__ == "__main__":
    unittest.main()
