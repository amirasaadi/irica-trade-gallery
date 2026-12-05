"""آزمون‌های مستقل از پایگاه داده برای فرمول و ترتیب تجمیع."""
import unittest
from decimal import Decimal

import pandas as pd

from build import INEQUALITIES, KEYS, SIZES, calculate, compare, month_id, period_stats


def fixture(rows):
    return pd.DataFrame(
        [(month_id(y, m), hs, country, customs, Decimal(usd))
         for y, m, hs, country, customs, usd in rows],
        columns=["month", *KEYS, "usd"],
    )


def distribution(entries):
    data = fixture([(1400, 1, *entry) for entry in entries])
    return period_stats(data, True)[1]


class TradeNetworkTVDTest(unittest.TestCase):
    def setUp(self):
        self.one = ("01010001", "الف", "الف")
        self.two = ("02020002", "ب", "ب")
        self.before = distribution([(*self.one, 4), (*self.two, 6)])

    def test_equal_and_scale_invariant(self):
        scaled = distribution([(*self.one, 12), (*self.two, 18)])
        for current in (self.before, scaled):
            self.assertEqual(compare(self.before, current), [[0] * 6 for _ in SIZES])

    def test_disjoint(self):
        other = distribution([("03030003", "ج", "ج", 5)])
        self.assertEqual(compare(self.before, other), [[100] * 6 for _ in SIZES])

    def test_symmetry_normalization_and_bounds(self):
        after = distribution([(*self.one, 7), (*self.two, 3)])
        forward = compare(self.before, after)
        reverse = compare(after, self.before)
        for previous, current, forward_values, reverse_values in zip(self.before, after, forward, reverse):
            for p, q, a, b in zip(previous, current, forward_values, reverse_values):
                self.assertAlmostEqual(p.sum(), 1)
                self.assertAlmostEqual(q.sum(), 1)
                self.assertGreaterEqual(a, 0)
                self.assertLessEqual(a, 100)
                self.assertAlmostEqual(a, b)
                self.assertAlmostEqual(a, 30)

    def test_all_projection_inequalities(self):
        # هر سه توزیع تک‌بعدی ثابت‌اند، ولی زوج‌ها و سه‌تایی‌ها تغییر می‌کنند.
        a = distribution([(*self.one, 1), (*self.two, 1)])
        b = distribution([("01010001", "ب", "ب", 1), ("02020002", "الف", "الف", 1)])
        for values in compare(a, b):
            self.assertEqual(values, [0, 0, 0, 100, 100, 100])
            for upper, lower in INEQUALITIES:
                self.assertGreaterEqual(values[upper], values[lower])

    def test_net_before_clipping_and_before_hs_truncation(self):
        window = fixture([
            (1399, 12, *self.one, 18), (1400, 1, *self.one, -8),
            (1400, 1, "01010002", "الف", "الف", -20), (1400, 1, *self.two, 10),
        ])
        stats, projected = period_stats(window, True)
        self.assertEqual(stats["negativeCount"], 1)
        self.assertEqual(stats["negativeUSD"], -20)
        self.assertEqual(stats["net"], 0)
        self.assertEqual(stats["positive"], 20)
        self.assertEqual(projected[0][0].to_dict(), {"01": .5, "02": .5})

    def test_rolling_window_across_year_and_missing_month(self):
        keys = [(1399, m) for m in range(9, 13)] + [(1400, 1), (1400, 2)]
        values = [10, 10, 10, -5, 5, 20]
        data = fixture([(y, m, *(self.one if i < 5 else self.two), values[i])
                        for i, (y, m) in enumerate(keys)])
        months = {month_id(*key) for key in keys}
        result = calculate(data, months, 2)
        point = result["comparisons"]["rolling"]["1400-02"]
        self.assertEqual(point["base"], "rolling:1399-11")
        self.assertEqual(point["current"], "rolling:1400-02")
        self.assertEqual(point["tvd"][-1][-1], 100)
        self.assertIsNone(result["comparisons"]["annual"]["1400-02"]["tvd"])

        missing = calculate(data, months - {month_id(1399, 12)}, 2)
        self.assertIsNone(missing["comparisons"]["rolling"]["1400-02"]["tvd"])

    def test_no_positive_mass_is_undefined(self):
        no_positive = distribution([(*self.one, -3), (*self.two, 0)])
        self.assertIsNone(compare(self.before, no_positive))


if __name__ == "__main__":
    unittest.main()
