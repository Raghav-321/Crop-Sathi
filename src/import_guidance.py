"""Install the exact CSV panel atomically. The optional SQLite release is read-only."""
import argparse
import csv
import math
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

REF = Path(__file__).resolve().parents[1] / "data/reference"
CSV = REF / "crop_sathi_reference.csv"
DB = REF / "agriculture.sqlite"
KEY = ("State", "Crop", "Season")
NUMBERS = ("water_min_mm", "water_max_mm", "surface_example_mm", "temp_min_c",
           "temp_max_c", "ph_min", "ph_max", "annual_rainfall_min_mm", "annual_rainfall_max_mm")
TEXT = ("soil", "sowing_window", "harvest_window", "practices", "water_source",
        "soil_climate_source", "calendar_source", "surface_source", "guidance_status")
COLUMNS = ("No.", *KEY, *NUMBERS, *TEXT, "local_validation_required")
# SQL identifiers come exclusively from this fixed schema.
NAMES = ", ".join(f'"{c}"' for c in COLUMNS)
SCHEMA = ", ".join(f'"{c}" REAL' for c in NUMBERS) + ", " + ", ".join(f'"{c}" TEXT' for c in TEXT)


def normalize(row):
    if set(row) != set(COLUMNS) or not all(row[k] for k in KEY):
        raise ValueError("Invalid guidance record")
    for k in NUMBERS + TEXT:
        if row[k] is None or str(row[k]).strip().lower() in ("", "nan", "null"):
            row[k] = None
        elif k in NUMBERS:
            row[k] = float(row[k])
            if not math.isfinite(row[k]):
                raise ValueError(f"Invalid number in {k}")
        elif k.endswith("_source"):
            url = urlsplit(row[k])
            if url.scheme != "https" or not url.hostname:
                raise ValueError(f"Invalid source in {k}")
    row["No."] = int(row["No."])
    row["local_validation_required"] = {"True":1,"False":0,"1":1,"0":0}[str(row["local_validation_required"])]
    return tuple(row[k] for k in COLUMNS)


def migrate(path=CSV, database=DB, mirror=None):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError("Unexpected reference CSV header")
        records = [normalize(r) for r in reader]
    keys = {row[1:4] for row in records}
    if len(keys) != len(records):
        raise ValueError("Duplicate State/Crop/Season")
    if mirror:
        with closing(sqlite3.connect(mirror.resolve().as_uri()+"?mode=ro", uri=True)) as other:
            other.row_factory = sqlite3.Row
            released = [normalize(dict(r)) for r in other.execute(f"SELECT {NAMES} FROM crop_guidance")]
            if sorted(records) != sorted(released):
                raise ValueError("CSV differs from supplied SQLite release")
    with closing(sqlite3.connect(database.resolve().as_uri()+"?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if len(keys) != 951 or keys != set(db.execute("SELECT state,crop,season FROM state_crops")):
            raise ValueError("Reference keys must match all 951 supported combinations exactly")
        db.execute(f"""CREATE TABLE IF NOT EXISTS crop_guidance (
            "No." INTEGER NOT NULL UNIQUE, State TEXT NOT NULL, Crop TEXT NOT NULL,
            Season TEXT NOT NULL, {SCHEMA}, local_validation_required INTEGER NOT NULL,
            PRIMARY KEY (State,Crop,Season))""")
        if sorted(db.execute(f"SELECT {NAMES} FROM crop_guidance")) != sorted(records):
            db.execute("DELETE FROM crop_guidance")
            placeholders = ",".join("?" for _ in COLUMNS)
            db.executemany(f"INSERT INTO crop_guidance ({NAMES}) VALUES ({placeholders})", records)
    return len(keys)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-sqlite",type=Path)
    print(migrate(mirror=parser.parse_args().check_sqlite), "exact guidance keys installed")
