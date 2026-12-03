import math
import unittest
from fractions import Fraction

from statistics_utils import mean, median, standard_deviation, variance


FUNCTIONS = (mean, median, variance, standard_deviation)


class StatisticsUtilsTests(unittest.TestCase):
    def test_mean_and_median(self):
        self.assertEqual(mean([1, 2, 3, 4]), 2.5)
        self.assertEqual(median([1, 2, 3]), 2)
        self.assertEqual(median([1, 2, 3, 4]), 2.5)

    def test_population_variance_and_standard_deviation(self):
        self.assertAlmostEqual(variance([1, 2, 3]), 2 / 3)
        self.assertAlmostEqual(standard_deviation([1, 2, 3]), math.sqrt(2 / 3))

    def test_negative_and_fractional_values(self):
        values = [-1.5, 0.5, 2.5]
        self.assertAlmostEqual(mean(values), 0.5)
        self.assertAlmostEqual(median(values), 0.5)
        self.assertAlmostEqual(variance(values), 8 / 3)
        self.assertAlmostEqual(standard_deviation(values), math.sqrt(8 / 3))

    def test_fraction_inputs(self):
        values = [Fraction(1, 2), Fraction(3, 2), Fraction(5, 2)]
        self.assertEqual(mean(values), Fraction(3, 2))
        self.assertEqual(median(values), Fraction(3, 2))
        self.assertEqual(variance(values), Fraction(2, 3))
        self.assertAlmostEqual(standard_deviation(values), math.sqrt(2 / 3))

    def test_single_element(self):
        for function in FUNCTIONS:
            with self.subTest(function=function.__name__):
                self.assertEqual(function([7.25]), 7.25 if function in (mean, median) else 0)

    def test_variance_and_standard_deviation_properties(self):
        values = [-2.0, 0.5, 3.0]
        shifted = [value + 7 for value in values]
        scaled = [value * 3 for value in values]
        original_variance = variance(values)
        deviation = standard_deviation(values)

        self.assertAlmostEqual(variance(shifted), original_variance)
        self.assertAlmostEqual(variance(scaled), 9 * original_variance)
        self.assertGreaterEqual(deviation, 0)
        self.assertAlmostEqual(deviation ** 2, original_variance)

    def test_all_functions_reject_empty_sequences(self):
        for function in FUNCTIONS:
            with self.subTest(function=function.__name__):
                with self.assertRaises(ValueError):
                    function([])

    def test_all_functions_reject_invalid_containers(self):
        for function in FUNCTIONS:
            for values in (None, 5, "123", {1, 2}):
                with self.subTest(function=function.__name__, values=values):
                    with self.assertRaises(TypeError):
                        function(values)

    def test_all_functions_reject_unsupported_elements(self):
        for function in FUNCTIONS:
            for value in (True, "1", 1 + 2j, object()):
                with self.subTest(function=function.__name__, value=value):
                    with self.assertRaises(TypeError):
                        function([value])

    def test_all_functions_reject_non_finite_values(self):
        for function in FUNCTIONS:
            for value in (float("nan"), float("inf"), float("-inf")):
                with self.subTest(function=function.__name__, value=value):
                    with self.assertRaises(ValueError):
                        function([value])


if __name__ == "__main__":
    unittest.main()
