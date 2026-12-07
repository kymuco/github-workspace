import unittest
import importlib.util


def present(module):
    return importlib.util.find_spec("factory_demo." + module) is not None


class FixtureTest(unittest.TestCase):
    def test_fixture(self):
        import factory_demo
        self.assertTrue(factory_demo.__doc__)


@unittest.skipUnless(present("bounds"), "bounds not implemented yet")
class BoundsTests(unittest.TestCase):
    def test_clamp(self):
        from factory_demo.bounds import clamp
        self.assertEqual([clamp(x, 0, 10) for x in (-2, 0, 4, 10, 12)], [0, 0, 4, 10, 10])
        self.assertEqual(clamp(7, 3, 3), 3)
        with self.assertRaises(ValueError):
            clamp(5, 9, 1)


@unittest.skipUnless(present("labels"), "labels not implemented yet")
class LabelsTests(unittest.TestCase):
    def test_normalize(self):
        from factory_demo.labels import normalize_label
        self.assertEqual(normalize_label("  alpha\t beta\n gamma "), "alpha beta gamma")
        self.assertEqual(normalize_label(" \t\n"), "")


@unittest.skipUnless(present("totals"), "totals not implemented yet")
class TotalsTests(unittest.TestCase):
    def test_sum_squares(self):
        from factory_demo.totals import sum_squares
        self.assertEqual(sum_squares([-3, 0, 4]), 25)
        self.assertEqual(sum_squares([]), 0)


@unittest.skipUnless(present("stats"), "stats not implemented yet")
class StatsTests(unittest.TestCase):
    def test_mean(self):
        from factory_demo.stats import mean
        self.assertEqual(mean([2, 4, 9]), 5)
        self.assertEqual(mean([-4, 1]), -1.5)
        with self.assertRaises(ValueError):
            mean([])


@unittest.skipUnless(present("report"), "integration not implemented yet")
class IntegrationTests(unittest.TestCase):
    def test_report(self):
        from factory_demo.report import build_report
        self.assertEqual(build_report("  alpha\t beta ", [2, 4, 9]),
                         {"label": "alpha beta", "mean": 5, "energy": 101, "level": 5})
        self.assertEqual(build_report("x", [12, 18]),
                         {"label": "x", "mean": 15, "energy": 468, "level": 10})
        self.assertEqual(build_report("x", [-4, 1]),
                         {"label": "x", "mean": -1.5, "energy": 17, "level": 0})
        with self.assertRaises(ValueError):
            build_report("empty", [])


if __name__ == "__main__":
    unittest.main()
