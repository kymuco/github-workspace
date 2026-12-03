"""Regression tests for independent population statistics utilities."""

import ast
from decimal import Decimal
from fractions import Fraction
import inspect
import math
import unittest

import statistics_utils
from statistics_utils import mean, median, variance, stddev


FUNCTIONS = (mean, median, variance, stddev)


class OneShot:
    def __init__(self, items):
        self.items = items
        self.iterations = 0

    def __iter__(self):
        self.iterations += 1
        if self.iterations > 1:
            raise AssertionError("iterable consumed more than once")
        return iter(self.items)


class InputContractTests(unittest.TestCase):
    def test_all_return_exact_float_type(self):
        for function in FUNCTIONS:
            with self.subTest(function=function.__name__):
                self.assertIs(type(function([1, 2, 3])), float)

    def test_one_shot_generator_consumed_once(self):
        for function in FUNCTIONS:
            with self.subTest(function=function.__name__):
                data = OneShot([1, 2, 3, 4])
                function(data)
                self.assertEqual(data.iterations, 1)

    def test_generator_expression_supported(self):
        self.assertEqual(mean(x for x in (1, 2, 3)), 2.0)
        self.assertEqual(median(x for x in (1, 2, 3)), 2.0)
        self.assertAlmostEqual(variance(x for x in (1, 2, 3)), 2 / 3)
        self.assertAlmostEqual(stddev(x for x in (1, 2, 3)), math.sqrt(2 / 3))

    def test_tuple_supported(self):
        for function in FUNCTIONS:
            with self.subTest(function=function.__name__):
                self.assertIsInstance(function((1, 2, 3)), float)

    def test_fraction_and_decimal_supported(self):
        for function in FUNCTIONS:
            with self.subTest(function=function.__name__):
                self.assertIsInstance(function([Fraction(1, 2), Decimal('1.5')]), float)

    def test_non_iterable_raises_type_error(self):
        for function in FUNCTIONS:
            for data in (None, 12, 2.5, True):
                with self.subTest(function=function.__name__, data=data):
                    with self.assertRaises(TypeError):
                        function(data)

    def test_non_numeric_elements_raise_type_error(self):
        for function in FUNCTIONS:
            for data in ([1, '2'], [1, None], [1, complex(1, 1)], '123', [1, object()]):
                with self.subTest(function=function.__name__, data=data):
                    with self.assertRaises(TypeError):
                        function(data)

    def test_bool_elements_raise_type_error(self):
        for function in FUNCTIONS:
            for data in ([True], [1, False], [True, 2]):
                with self.subTest(function=function.__name__, data=data):
                    with self.assertRaises(TypeError):
                        function(data)

    def test_empty_inputs_raise_value_error(self):
        for function in FUNCTIONS:
            for data in ([], (), iter(()), ''):
                with self.subTest(function=function.__name__, data=data):
                    with self.assertRaises(ValueError):
                        function(data)

    def test_nan_and_infinities_raise_value_error(self):
        for function in FUNCTIONS:
            for value in (float('nan'), float('inf'), float('-inf'), Decimal('NaN'), Decimal('Infinity')):
                with self.subTest(function=function.__name__, value=str(value)):
                    with self.assertRaises(ValueError):
                        function([1, value])

    def test_unrepresentable_large_integer_raises_value_error(self):
        for function in FUNCTIONS:
            with self.subTest(function=function.__name__):
                with self.assertRaises(ValueError):
                    function([10 ** 1000])

    def test_independent_of_sequence_utils(self):
        tree = ast.parse(inspect.getsource(statistics_utils))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertFalse(any(name.name == 'sequence_utils' for name in node.names))
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'sequence_utils')

    def test_module_uses_only_standard_library(self):
        tree = ast.parse(inspect.getsource(statistics_utils))
        names = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.extend(alias.name.split('.')[0] for alias in node.names)
            if isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module.split('.')[0])
        self.assertTrue(set(names) <= {'math', 'decimal', 'numbers'})


class MeanTests(unittest.TestCase):
    def test_single_value(self):
        self.assertEqual(mean([7]), 7.0)

    def test_odd_and_even_counts(self):
        self.assertEqual(mean([1, 2, 3]), 2.0)
        self.assertEqual(mean([1, 2, 3, 4]), 2.5)

    def test_negative_and_fractional(self):
        self.assertAlmostEqual(mean([-2.5, 1.5, 4]), 1.0)

    def test_constant_values(self):
        self.assertEqual(mean([3.5] * 20), 3.5)

    def test_cancellation_uses_compensated_sum(self):
        self.assertAlmostEqual(mean([1e16, 1.0, -1e16]), 1 / 3)

    def test_large_finite_values_do_not_overflow_raw_sum(self):
        self.assertEqual(mean([1e308, 1e308]), 1e308)
        self.assertEqual(mean([-1e308, 1e308]), 0.0)

    def test_non_mutating(self):
        data = [3, 1, 2]
        mean(data)
        self.assertEqual(data, [3, 1, 2])


class MedianTests(unittest.TestCase):
    def test_single_value(self):
        self.assertEqual(median([7]), 7.0)

    def test_odd_count_unsorted(self):
        self.assertEqual(median([8, -1, 4]), 4.0)

    def test_even_count_unsorted(self):
        self.assertEqual(median([8, -1, 4, 3]), 3.5)

    def test_even_count_negative(self):
        self.assertEqual(median([-8, -2, -4, -6]), -5.0)

    def test_constant_values(self):
        self.assertEqual(median([2.5] * 10), 2.5)

    def test_even_large_values_avoid_overflow(self):
        self.assertEqual(median([1e308, 1e308]), 1e308)
        self.assertEqual(median([-1e308, 1e308]), 0.0)

    def test_does_not_sort_input_in_place(self):
        data = [3, 1, 2]
        median(data)
        self.assertEqual(data, [3, 1, 2])


class VarianceTests(unittest.TestCase):
    def test_single_value(self):
        self.assertEqual(variance([7]), 0.0)

    def test_population_divisor_n(self):
        self.assertAlmostEqual(variance([1, 2, 3]), 2 / 3)
        self.assertEqual(variance([1, 3]), 1.0)

    def test_negative_and_fractional_values(self):
        self.assertAlmostEqual(variance([-1.5, 0.5, 2.5]), 8 / 3)

    def test_constant_values(self):
        self.assertEqual(variance([5.25] * 100), 0.0)

    def test_large_offset_with_small_spread(self):
        self.assertAlmostEqual(variance([1e9 - 1, 1e9, 1e9 + 1]), 2 / 3)

    def test_large_representable_variance(self):
        self.assertAlmostEqual(variance([-1e154, 1e154]) / 1e308, 1.0, places=12)

    def test_unrepresentable_variance_rejected(self):
        with self.assertRaises(ValueError):
            variance([-1e308, 1e308])


class StddevTests(unittest.TestCase):
    def test_single_value(self):
        self.assertEqual(stddev([7]), 0.0)

    def test_population_standard_deviation(self):
        self.assertEqual(stddev([1, 3]), 1.0)
        self.assertAlmostEqual(stddev([1, 2, 3]), math.sqrt(2 / 3))

    def test_negative_fractional_values(self):
        self.assertAlmostEqual(stddev([-1.5, 0.5, 2.5]), math.sqrt(8 / 3))

    def test_constant_values(self):
        self.assertEqual(stddev([5.25] * 100), 0.0)

    def test_consistent_with_sqrt_variance(self):
        data = [0.2, 0.5, 0.8, 1.1]
        self.assertEqual(stddev(data), math.sqrt(variance(data)))

    def test_unrepresentable_variance_rejected(self):
        with self.assertRaises(ValueError):
            stddev([-1e308, 1e308])


if __name__ == '__main__':
    unittest.main()
