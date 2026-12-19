import csv
import math
import unittest

from src.preprocessing import DATA, DROP, TARGET


def read(path):
    with (DATA / path).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


class TestData(unittest.TestCase):
    @unittest.skipUnless((DATA / "raw/crop_yield.csv").exists(), "Private yield CSV unavailable")
    def test_exports(self):
        raw = read("raw/crop_yield.csv")
        self.assertEqual(read("interim/coconut.csv"), [r for r in raw if r["crop"] == "Coconut"])
        self.assertEqual(read("interim/zero_yield_review.csv"),
                         [r for r in raw if float(r["yield_t_ha"]) == 0])
        main = [r for r in raw if r["crop"] != "Coconut"]
        total = 0
        for name, years in [("train", range(2001, 2017)), ("validation", (2017, 2018)),
                            ("test", (2019,)), ("bonus_2020", (2020,))]:
            rows = read(f"processed/{name}.csv")
            expected = sorted((r for r in main if int(r["crop_year"]) in years),
                              key=lambda r: r["crop_year"])
            self.assertEqual(len(rows), len(expected))
            total += len(rows)
            self.assertFalse(DROP.intersection(rows[0]))
            for row, original in zip(rows, expected):
                for key in original.keys() - DROP:
                    self.assertEqual(row[key], original[key])
                self.assertAlmostEqual(math.expm1(float(row[TARGET])), float(original["yield_t_ha"]))
                for key in ("fertilizer_kg", "pesticide_kg"):
                    self.assertAlmostEqual(float(row[key + "_ha"]) * float(row["area_ha"]),
                                           float(original[key]), delta=1e-5)
        self.assertEqual(total, len(main))
