"""Prepare chronological yield splits using only the Python standard library."""

import csv
import math
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
TARGET = "log1p_yield_t_ha"
DROP = {
    "production_t", "computed_yield_t_ha", "yield_abs_difference_source_units",
    "yield_disagreement_gt_0_01", "previous_year_reported_yield_t_ha",
    "solar_mj_m2_day", "monthly_rain_sum_mm", "monthly_days_sum",
    "season_months_expected", "representative_city", "is_complete_year",
    "soil_source", "monthly_season_alignment_ok", "fertilizer_kg",
    "pesticide_kg", "yield_t_ha",
}


def split_name(year):
    if 2001 <= year <= 2016:
        return "train"
    if year in (2017, 2018):
        return "validation"
    if year == 2019:
        return "test"
    if year == 2020:
        return "bonus_2020"
    raise ValueError(f"Unexpected crop year {year}")


def transform(row):
    area = float(row["area_ha"])
    reported = float(row["yield_t_ha"])
    if area <= 0 or reported < 0 or not all(map(math.isfinite, (area, reported))):
        raise ValueError("Expected positive area and nonnegative finite yield")
    if row["previous_year_reported_yield_t_ha"] != row["lag1_yield_t_ha"]:
        raise ValueError("Lag columns differ. Review before dropping one.")
    result = {k: v for k, v in row.items() if k not in DROP}
    for name in ("fertilizer", "pesticide"):
        result[f"{name}_kg_ha"] = float(row[f"{name}_kg"]) / area
    result[TARGET] = math.log1p(reported)
    return result


def save(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(path.name, len(rows))


def main():
    splits = {name: [] for name in ("train", "validation", "test", "bonus_2020")}
    coconut, zeros = [], []
    with (DATA / "raw/crop_yield.csv").open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fields = reader.fieldnames
        for row in reader:
            if float(row['yield_t_ha']) == 0:
                zeros.append(row)
            if row["crop"].strip().casefold() == "coconut":
                coconut.append(row)
                continue
            splits[split_name(int(row["crop_year"]))].append(transform(row))

    save(DATA / "interim/coconut.csv", fields, coconut)
    save(DATA / "interim/zero_yield_review.csv", fields, zeros)
    columns = list(splits["train"][0])
    for name, rows in splits.items():
        rows.sort(key=lambda row: int(row["crop_year"]))
        save(DATA / "processed" / f"{name}.csv", columns, rows)


if __name__ == "__main__":
    main()
