"""Unit tests for sequence utilities and their input contract."""

import unittest
from decimal import Decimal
from fractions import Fraction

from sequence_utils import cumulative_sum, moving_average, chunked


class CumulativeSumTests(unittest.TestCase):
    def test_running_totals_for_list(self):
        self.assertEqual(cumulative_sum([1, 2, 3, 4]), [1, 3, 6, 10])

    def test_tuple_and_generator_inputs(self):
        self.assertEqual(cumulative_sum((2, -1, 4)), [2, 1, 5])
        self.assertEqual(cumulative_sum(x for x in (1, 3, 5)), [1, 4, 9])

    def test_empty_input(self):
        self.assertEqual(cumulative_sum([]), [])

    def test_integer_results_remain_integers(self):
        result = cumulative_sum([1, 2, 3])
        self.assertTrue(all(type(value) is int for value in result))

    def test_fraction_arithmetic_is_preserved(self):
        result = cumulative_sum([Fraction(1, 3), Fraction(1, 6)])
        self.assertEqual(result, [Fraction(1, 3), Fraction(1, 2)])
        self.assertTrue(all(isinstance(value, Fraction) for value in result))

    def test_decimal_arithmetic_is_preserved(self):
        result = cumulative_sum([Decimal("0.1"), Decimal("0.2")])
        self.assertEqual(result, [Decimal("0.1"), Decimal("0.3")])
        self.assertTrue(all(isinstance(value, Decimal) for value in result))

    def test_negative_values(self):
        self.assertEqual(cumulative_sum([-2, 5, -4]), [-2, 3, -1])

    def test_bool_is_rejected(self):
        with self.assertRaises(TypeError):
            cumulative_sum([1, True, 2])

    def test_non_numeric_item_is_rejected(self):
        with self.assertRaises(TypeError):
            cumulative_sum([1, "2", 3])

    def test_complex_number_is_rejected(self):
        with self.assertRaises(TypeError):
            cumulative_sum([1, 2j])

    def test_non_iterable_is_rejected(self):
        with self.assertRaises(TypeError):
            cumulative_sum(None)

    def test_text_and_bytes_are_rejected(self):
        for values in ("123", b"123", bytearray(b"123")):
            with self.subTest(values=values):
                with self.assertRaises(TypeError):
                    cumulative_sum(values)

    def test_mapping_and_unordered_set_are_rejected(self):
        with self.assertRaises(TypeError):
            cumulative_sum({"a": 1})
        with self.assertRaises(TypeError):
            cumulative_sum({1, 2, 3})

    def test_non_finite_values_are_rejected(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    cumulative_sum([1, value])

    def test_non_finite_decimal_is_rejected(self):
        with self.assertRaises(ValueError):
            cumulative_sum([Decimal("NaN")])

    def test_float_overflow_in_running_total_is_rejected(self):
        with self.assertRaises(ValueError):
            cumulative_sum([1e308, 1e308])


class MovingAverageTests(unittest.TestCase):
    def test_basic_sliding_windows(self):
        self.assertEqual(moving_average([1, 2, 3, 4], 2), [1.5, 2.5, 3.5])

    def test_window_one_returns_values_as_averages(self):
        self.assertEqual(moving_average([2, 4, 6], 1), [2.0, 4.0, 6.0])

    def test_window_equal_to_length(self):
        self.assertEqual(moving_average([1, 2, 3], 3), [2.0])

    def test_window_larger_than_length_returns_empty(self):
        self.assertEqual(moving_average([1, 2], 3), [])

    def test_empty_input_returns_empty(self):
        self.assertEqual(moving_average([], 1), [])

    def test_generator_input(self):
        self.assertEqual(moving_average((x for x in (1, 2, 3, 4)), 3), [2.0, 3.0])

    def test_fraction_arithmetic_is_preserved(self):
        result = moving_average([Fraction(1, 2), Fraction(3, 2)], 2)
        self.assertEqual(result, [Fraction(1, 1)])
        self.assertIsInstance(result[0], Fraction)

    def test_decimal_arithmetic_is_preserved(self):
        result = moving_average([Decimal("0.1"), Decimal("0.2")], 2)
        self.assertEqual(result, [Decimal("0.15")])
        self.assertIsInstance(result[0], Decimal)

    def test_negative_values(self):
        self.assertEqual(moving_average([-2, 2, 4], 2), [0.0, 3.0])

    def test_non_integer_window_is_rejected(self):
        for window in (1.5, "2", None):
            with self.subTest(window=window):
                with self.assertRaises(TypeError):
                    moving_average([1, 2], window)

    def test_bool_window_is_rejected(self):
        with self.assertRaises(TypeError):
            moving_average([1, 2], True)

    def test_zero_or_negative_window_is_rejected(self):
        for window in (0, -1):
            with self.subTest(window=window):
                with self.assertRaises(ValueError):
                    moving_average([1, 2], window)

    def test_bool_value_is_rejected(self):
        with self.assertRaises(TypeError):
            moving_average([1, False], 1)

    def test_non_numeric_value_is_rejected(self):
        with self.assertRaises(TypeError):
            moving_average([1, "2"], 1)

    def test_non_finite_value_is_rejected(self):
        with self.assertRaises(ValueError):
            moving_average([1, float("nan")], 1)

    def test_overflowing_window_total_is_rejected(self):
        with self.assertRaises(ValueError):
            moving_average([1e308, 1e308], 2)


class ChunkedTests(unittest.TestCase):
    def test_even_chunks(self):
        self.assertEqual(chunked([1, 2, 3, 4], 2), [[1, 2], [3, 4]])

    def test_final_chunk_may_be_shorter(self):
        self.assertEqual(chunked([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])

    def test_size_larger_than_input(self):
        self.assertEqual(chunked([1, 2], 5), [[1, 2]])

    def test_size_one(self):
        self.assertEqual(chunked([1, 2], 1), [[1], [2]])

    def test_empty_input(self):
        self.assertEqual(chunked([], 3), [])

    def test_tuple_and_generator_inputs(self):
        self.assertEqual(chunked((1, 2, 3), 2), [[1, 2], [3]])
        self.assertEqual(chunked((x for x in range(4)), 3), [[0, 1, 2], [3]])

    def test_string_is_chunked_as_items(self):
        self.assertEqual(chunked("abcde", 2), [["a", "b"], ["c", "d"], ["e"]])

    def test_non_iterable_is_rejected(self):
        with self.assertRaises(TypeError):
            chunked(None, 2)

    def test_mapping_and_set_are_rejected(self):
        with self.assertRaises(TypeError):
            chunked({"a": 1}, 2)
        with self.assertRaises(TypeError):
            chunked({1, 2}, 2)

    def test_non_integer_size_is_rejected(self):
        for size in (1.5, "2", None):
            with self.subTest(size=size):
                with self.assertRaises(TypeError):
                    chunked([1, 2], size)

    def test_bool_size_is_rejected(self):
        with self.assertRaises(TypeError):
            chunked([1, 2], True)

    def test_zero_or_negative_size_is_rejected(self):
        for size in (0, -1):
            with self.subTest(size=size):
                with self.assertRaises(ValueError):
                    chunked([1, 2], size)


if __name__ == "__main__":
    unittest.main()
