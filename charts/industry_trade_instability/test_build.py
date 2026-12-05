"""Numerical, calendar and missingness regressions for the industry heatmap."""
import json
import unittest
from decimal import Decimal
from pathlib import Path

import pandas as pd

from build import calculate, DISPLAY, FIRST, MEASURES, network, summary


def fixture(rows):
    # Integer identifiers stand for relationships in tests only.
    return pd.DataFrame.from_records(
        [(month, f"{key:08d}", str(key), "C", Decimal(usd), Decimal(kg))
         for month, key, usd, kg in rows], columns=["month", *network.KEYS, *MEASURES])


START = DISPLAY[0]


class IndustryHeatmapTest(unittest.TestCase):
    def test_equal_scale_weights_and_counts(self):
        rows = fixture([(START-1, 1, 4, 8), (START-1, 2, 6, 2),
                        (START, 1, 8, 4), (START, 2, 12, 6),
                        (START+1, 1, 8, 4), (START+1, 2, 12, 6),
                        (START+2, 3, 10, 10), (START+3, 4, 5, 5), (START+3, 3, 5, 5)])
        coverage = set(rows.month)
        usd = calculate(rows, coverage, "usd")
        kg = calculate(rows, coverage, "kg")
        points = usd["comparisons"]["mom"]
        for index in (0, 1):
            self.assertEqual(points[index]["tvd"], [0] * 6)
        self.assertAlmostEqual(kg["comparisons"]["mom"][0]["tvd"][-1], 40)
        # All HS-country-customs keys disappear, but the customs office is identical.
        self.assertEqual(points[2]["tvd"], [100, 100, 0, 100, 100, 100])
        self.assertEqual(points[2]["shared"][-1], 0)
        self.assertEqual(points[3]["shared"][-1], 1)
        periods = usd["periods"][1]
        for offset, entered, exited in [(2, 1, 2), (3, 1, 0)]:
            i = START + offset - FIRST
            common = points[offset]["shared"][-1]
            self.assertEqual(periods[i]["active"][-1] - common, entered)
            self.assertEqual(periods[i-1]["active"][-1] - common, exited)

    def test_rolling_signed_net_before_shares_and_calendar_boundaries(self):
        rows = fixture([(START-5, 1, 10, 10), (START-4, 1, 4, 4), (START-3, 2, 6, 6),
                        (START-2, 1, 10, 10), (START-1, 1, -6, -6), (START, 2, 6, 6),
                        (START, 3, -5, -5), (START-12, 2, 7, 7)])
        coverage = set(rows.month)
        cube = calculate(rows, coverage, "usd")
        rolling = cube["periods"][3][START-FIRST]
        self.assertEqual((rolling["positive"], rolling["net"], rolling["negativeCount"]), (10, 5, 1))
        self.assertAlmostEqual(cube["comparisons"]["rolling"][0]["tvd"][-1], 30)
        self.assertAlmostEqual(cube["comparisons"]["yoy"][0]["tvd"][-1], 0)
        self.assertIsNone(cube["comparisons"]["mom"][0])  # previous net is negative only
        missing = calculate(rows, coverage - {START-4}, "usd")
        self.assertIsNone(missing["comparisons"]["rolling"][0])
        self.assertIsNotNone(missing["comparisons"]["yoy"][0])

    def test_absence_gap_and_zero_mass(self):
        rows = fixture([(START-1, 1, 10, 10), (START+1, 1, 5, 5), (START+2, 1, 0, 0)])
        valid = {START-1, START, START+1, START+2}
        cube = calculate(rows, valid, "usd")
        self.assertEqual([p["status"] for p in cube["periods"][1][12:16]],
                         ["absent", "valid", "empty", "incomplete"])
        self.assertTrue(all(c is None for c in cube["comparisons"]["mom"]))
        empty = calculate(rows.iloc[:0], valid, "kg")
        self.assertTrue(all(s["latest"] is None for s in empty["summary"]["mom"]))

    def test_matched_months_peak_and_zero_baseline(self):
        points = [None] * 60
        for year in range(5):
            points[12*year] = {"tvd": [0 if year < 4 else 20]}
            points[12*year+2] = {"tvd": [20 if year < 4 else 40]}
        points[49] = {"tvd": [80]}  # valid peak, insufficient historical coverage
        result = summary(points, 0)
        self.assertEqual((result["months"], result["past"], result["latest"], result["delta"],
                          result["ratio"], result["peakMonths"]), ([1, 3], 10, 30, 20, 3, [2]))
        points[2] = None
        self.assertIsNone(summary(points, 0)["ratio"])

    def test_published_snapshot(self):
        folder = Path(__file__).resolve().parent
        payload = (folder / "data.js").read_text().removeprefix("const INDUSTRY_TVD = ").removesuffix(";\n")
        data = json.loads(payload)
        self.assertEqual(sorted(map(int, data["industries"])), list(range(1, 14)))
        for scopes in data["series"].values():
            for industry in scopes.values():
                for measure in MEASURES:
                    cube = industry[measure]
                    for mode, (width, lag) in data["modes"].items():
                        self.assertEqual(len(cube["comparisons"][mode]), 60)
                        self.assertEqual(cube["summary"][mode],
                                         [summary(cube["comparisons"][mode], i) for i in range(6)])
                        periods = cube["periods"][str(width)]
                        for i, point in enumerate(cube["comparisons"][mode], DISPLAY[0]-FIRST):
                            a, b = periods[i-lag], periods[i]
                            self.assertEqual(point is not None, a["status"] == b["status"] == "valid")
                            if point:
                                for j, score in enumerate(point["tvd"]):
                                    self.assertTrue(0 <= score <= 100)
                                    self.assertTrue(0 <= point["shared"][j] <= min(a["active"][j], b["active"][j]))


if __name__ == "__main__":
    unittest.main()
