import json
import sqlite3
from contextlib import closing
from fastapi import HTTPException
from src.feature_engineering import REF

DB = REF/"agriculture.sqlite"
MISSING = "Verified local reference data unavailable."

def query(sql, params=()):
    try:
        with closing(sqlite3.connect(DB.as_uri()+"?mode=ro",uri=True)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(sql,params)]
    except sqlite3.Error as exc:
        raise HTTPException(503,"Reference database unavailable") from exc

def lookup(state,crop,season):
    rows = query("SELECT * FROM state_crops WHERE state=? AND crop=? AND season=?",(state,crop,season))
    if not rows:
        raise HTTPException(422,"Unsupported state, crop or season. Choose a listed combination.")
    row = rows[0]
    for col in ("defaults","low","high"):
        row[col] = json.loads(row[col])
    return row

def requirements(state,crop):
    return query("SELECT * FROM crop_requirements WHERE state IN ('*',?) AND crop=?",(state,crop))
