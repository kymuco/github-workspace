"""Tests for the independent sequence utilities."""

import math
import unittest
from fractions import Fraction

from sequence_utils import cumulative_sum, first_differences, moving_average


class SequenceUtilsTests(unittest.TestCase):
    def test_cumulative_sum_basic(self):
        self.assertEqual(cumulative_sum([1, 2, 3, 4]), [1.0, 3.0, 6.0, 10.0])

    def test_cumulative_sum_negative_and_fractional(self):
        self.assertEqual(cumulative_sum([-1.5, 2.0, -0.25]), [-1.5, 0.5, 0.25])

    def test_cumulative_sum_empty_and_singleton(self):
        self.assertEqual(cumulative_sum([]), [])
        self.assertEqual(cumulative_sum([7]), [7.0])

    def test_first_differences_basic(self):
        self.assertEqual(first_differences([2, 5, 4, 10]), [3.0, -1.0, 6.0])

    def test_first_differences_negative_and_fractional(self):
        self.assertEqual(first_differences([-1.5, -0.5, 2.0]), [1.0, 2.5])

    def test_first_differences_empty_and_singleton(self):
        self.assertEqual(first_differences([]), [])
        self.assertEqual(first_differences([9]), [])

    def test_moving_average_basic_and_result_length(self):
        data = [1, 2, 3, 4, 5]
        self.assertEqual(moving_average(data, 2), [1.5, 2.5, 3.5, 4.5])
        self.assertEqual(moving_average(data, 3), [2.0, 3.0, 4.0])
        self.assertEqual(len(moving_average(data, 3)), len(data) - 3 + 1)

    def test_moving_average_negative_and_fractional(self):
        self.assertEqual(moving_average([-3.5, -1.5, 2.0], 2), [-2.5, 0.25])

    def test_moving_average_window_one(self):
        self.assertEqual(moving_average([-1, 2.5, 4], 1), [-1.0, 2.5, 4.0])

    def test_moving_average_full_window(self):
        self.assertEqual(moving_average([2, 4, 6, 8], 4), [5.0])
        self.assertEqual(moving_average([7], 1), [7.0])

    def test_generators_consumed_once(self):
        class SinglePass:
            def __init__(self, items):
                self.items = items
                self.calls = 0

            def __iter__(self):
                self.calls += 1
                if self.calls > 1:
                    raise AssertionError("iterable consumed more than once")
                return iter(self.items)

        for function, expected in (
            (cumulative_sum, [1.0, 3.0, 6.0]),
            (first_differences, [1.0, 1.0]),
        ):
            with self.subTest(function=function.__name__):
                data = SinglePass([1, 2, 3])
                self.assertEqual(function(data), expected)
                self.assertEqual(data.calls, 1)

        data = SinglePass([1, 2, 3])
        self.assertEqual(moving_average(data, 2), [1.5, 2.5])
        self.assertEqual(data.calls, 1)

    def test_generator_expressions_and_fraction_inputs(self):
        self.assertEqual(cumulative_sum(x for x in [1, 2, 3]), [1.0, 3.0, 6.0])
        self.assertEqual(first_differences(x for x in [1, 2, 3]), [1.0, 1.0])
        self.assertEqual(moving_average((x for x in [1, 2, 3]), 2), [1.5, 2.5])
        self.assertEqual(cumulative_sum([Fraction(1, 2), Fraction(1, 4)]), [0.5, 0.75])

    def test_empty_generator(self):
        self.assertEqual(cumulative_sum(iter(())), [])
        self.assertEqual(first_differences(iter(())), [])
        with self.assertRaises(ValueError):
            moving_average(iter(()), 1)

    def test_moving_average_rejects_empty_and_oversized_window(self):
        for data, window in (([], 1), ([1, 2], 3)):
            with self.subTest(data=data, window=window):
                with self.assertRaises(ValueError):
                    moving_average(data, window)

    def test_moving_average_invalid_window_type(self):
        for window in (True, False, 2.0, "2", None, 1 + 0j):
            with self.subTest(window=window):
                with self.assertRaises(TypeError):
                    moving_average([1, 2], window)

    def test_moving_average_invalid_window_range(self):
        for window in (0, -1, -100):
            with self.subTest(window=window):
                with self.assertRaises(ValueError):
                    moving_average([1, 2], window)

    def test_invalid_iterables(self):
        for function in (cumulative_sum, first_differences, lambda data: moving_average(data, 1)):
            for data in (None, 3, 2.5, object(), "", "123", b"123"):
                with self.subTest(function=function, data=data):
                    with self.assertRaises(TypeError):
                        function(data)

    def test_invalid_elements(self):
        for function in (cumulative_sum, first_differences, lambda data: moving_average(data, 1)):
            for item in (True, False, "2", None, 1 + 2j, object()):
                with self.subTest(function=function, item=item):
                    with self.assertRaises(TypeError):
                        function([1, item])

    def test_nan_and_infinity(self):
        for function in (cumulative_sum, first_differences, lambda data: moving_average(data, 1)):
            for item in (math.nan, math.inf, -math.inf):
                with self.subTest(function=function, item=item):
                    with self.assertRaises(ValueError):
                        function([1, item])

    def test_results_are_float_lists(self):
        for result in (
            cumulative_sum([1, 2, 3]),
            first_differences([1, 2, 3]),
            moving_average([1, 2, 3], 2),
        ):
            self.assertIsInstance(result, list)
            self.assertTrue(all(type(value) is float for value in result))

    def test_input_list_is_not_modified(self):
        data = [3, 1, 4]
        cumulative_sum(data)
        first_differences(data)
        moving_average(data, 2)
        self.assertEqual(data, [3, 1, 4])

    def test_moving_average_large_finite_values(self):
        self.assertEqual(moving_average([1e308, 1e308], 2), [1e308])


if __name__ == "__main__":
    unittest.main()
