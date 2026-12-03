import unittest

from silverwolf_smoke import clamp


class ClampTests(unittest.TestCase):
    def test_value_below_minimum(self):
        self.assertEqual(clamp(2, 5, 10), 5)

    def test_value_above_maximum(self):
        self.assertEqual(clamp(12, 5, 10), 10)

    def test_minimum_boundary(self):
        self.assertEqual(clamp(5, 5, 10), 5)

    def test_maximum_boundary(self):
        self.assertEqual(clamp(10, 5, 10), 10)

    def test_interior_value(self):
        self.assertEqual(clamp(7, 5, 10), 7)

    def test_negative_values(self):
        self.assertEqual(clamp(-8, -5, -1), -5)
        self.assertEqual(clamp(-3, -5, -1), -3)
        self.assertEqual(clamp(0, -5, -1), -1)

    def test_equal_bounds(self):
        self.assertEqual(clamp(3, 5, 5), 5)
        self.assertEqual(clamp(5, 5, 5), 5)
        self.assertEqual(clamp(7, 5, 5), 5)

    def test_invalid_bounds(self):
        with self.assertRaises(ValueError):
            clamp(5, 10, 5)


if __name__ == "__main__":
    unittest.main()
