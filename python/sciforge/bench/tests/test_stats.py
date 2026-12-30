"""Selftest for the domain-free stats primitives (pure stdlib, no benchmark needed)."""

import statistics
import unittest

from sciforge.bench import (
    ascii_boxplot,
    ascii_ecdf,
    bootstrap_ci,
    geomean_ci,
    median_iqr,
    ratio_ci,
)


class BootstrapTest(unittest.TestCase):
    def test_constant_sample_has_a_degenerate_ci(self):
        # Every resample of a constant is that constant, so the CI collapses to [x, x].
        low, high = bootstrap_ci([5.0] * 8, statistics.fmean)
        self.assertEqual((low, high), (5.0, 5.0))

    def test_needs_at_least_one_sample(self):
        with self.assertRaises(ValueError):
            bootstrap_ci([], statistics.fmean)


class GeomeanTest(unittest.TestCase):
    def test_reciprocal_pair_is_unity(self):
        # geomean of [2, 1/2] = sqrt(2 * 0.5) = 1.0, with a CI that brackets it.
        point, low, high = geomean_ci([2.0, 0.5])
        self.assertAlmostEqual(point, 1.0, places=12)
        self.assertLessEqual(low, point)
        self.assertLessEqual(point, high)

    def test_needs_at_least_one_ratio(self):
        with self.assertRaises(ValueError):
            geomean_ci([])


class RatioTest(unittest.TestCase):
    def test_ratio_of_constant_medians(self):
        point, low, high = ratio_ci([4.0] * 5, [2.0] * 5)
        self.assertEqual((point, low, high), (2.0, 2.0, 2.0))


class MedianIqrTest(unittest.TestCase):
    def test_quartiles_exclusive_rule(self):
        median, q1, q3, iqr, minimum = median_iqr([1, 2, 3, 4, 5])
        self.assertEqual(median, 3)
        self.assertEqual((q1, q3), (1.5, 4.5))  # exclusive: median of halves, dropping the 3
        self.assertEqual(iqr, q3 - q1)
        self.assertEqual(minimum, 1)

    def test_single_sample(self):
        self.assertEqual(median_iqr([7.0]), (7.0, 7.0, 7.0, 0.0, 7.0))

    def test_median_iqr_known_sequence(self):
        # [1..8]: median (4+5)/2 = 4.5; lower half [1,2,3,4] -> q1 = (2+3)/2 = 2.5; upper [5,6,7,8] ->
        # q3 = (6+7)/2 = 6.5; IQR = 4.0; min = 1. Recomputed by hand, an oracle for the quartile rule.
        self.assertEqual(median_iqr(list(range(1, 9))), (4.5, 2.5, 6.5, 4.0, 1))

    def test_two_sample_boundary(self):
        # N=2 [3,9]: median = 6; the single-element halves give q1 = 3, q3 = 9, IQR = 6.
        self.assertEqual(median_iqr([3, 9]), (6.0, 3, 9, 6, 3))

    def test_geomean_of_a_known_ratio(self):
        # Every paired ratio is 2.0, so the geometric mean is exactly 2.0 and the CI brackets it.
        point, low, high = geomean_ci([2.0, 2.0, 2.0, 2.0])
        self.assertAlmostEqual(point, 2.0)
        self.assertLessEqual(low, 2.0)
        self.assertGreaterEqual(high, 2.0)

    def test_bootstrap_is_deterministic_by_seed(self):
        # A fixed rng makes the resampling reproducible — two runs with the same seed agree exactly.
        import random
        import statistics
        samples = [1.0, 2.0, 4.0, 8.0, 16.0]
        first = bootstrap_ci(samples, statistics.mean, rng=random.Random(20260703))
        second = bootstrap_ci(samples, statistics.mean, rng=random.Random(20260703))
        self.assertEqual(first, second)
        # a different seed generally gives a different interval (a weak check that the seed is used)
        other = bootstrap_ci(samples, statistics.mean, rng=random.Random(1))
        self.assertNotEqual(first, other)


class BoxplotTest(unittest.TestCase):
    def test_two_series_render_two_rows_plus_an_axis(self):
        out = ascii_boxplot([[1, 2, 3, 4], [2, 4, 6, 8]], ["a", "b"])
        lines = out.splitlines()
        self.assertEqual(len(lines), 3)        # two series rows + one shared axis row
        self.assertTrue(lines[0].startswith("a"))
        self.assertTrue(lines[1].startswith("b"))
        self.assertIn("█", lines[0])           # the median marker is drawn

    def test_empty_series_is_empty(self):
        self.assertEqual(ascii_boxplot([[], []], ["a", "b"]), "")


class EcdfTest(unittest.TestCase):
    def test_renders_a_grid_with_axis(self):
        out = ascii_ecdf([1, 2, 3, 4, 5], width=12, height=4)
        lines = out.splitlines()
        self.assertEqual(len(lines), 6)        # height rows + underline + label row
        self.assertIn("█", out)

    def test_empty_is_empty(self):
        self.assertEqual(ascii_ecdf([]), "")



class EmptySeriesTest(unittest.TestCase):
    def test_a_series_without_samples_is_a_row_that_says_so(self):
        text = ascii_boxplot([[1.0, 2.0, 3.0], []], ["full", "empty"])
        self.assertIn("(no samples)", text)
        self.assertEqual(len(text.splitlines()), 3)


if __name__ == "__main__":
    unittest.main()


class PercentileBoundsTest(unittest.TestCase):
    def test_the_bounds_leave_as_many_values_on_each_side(self):
        from sciforge.bench.stats import _percentile_bounds

        ordered = list(range(1000))
        for level, low, high in ((0.95, 25, 974), (0.9, 50, 949), (0.8, 100, 899)):
            with self.subTest(level=level):
                self.assertEqual(_percentile_bounds(ordered, level), (low, high))
                self.assertEqual(low, len(ordered) - 1 - high)

