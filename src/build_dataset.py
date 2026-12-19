"""Build a serving snapshot from pre-test records, without touching the input splits."""
from src.import_guidance import migrate
import sqlite3
import hashlib
import pandas as pd
import numpy as np
from src.feature_engineering import ROOT, REF, REPORT, KEY, UNITS, TARGET, read

def main():
    df = pd.concat([read("train"),read("validation")],ignore_index=True)
    df["yield_value"] = np.expm1(df[TARGET])
    df.nlargest(30,"yield_value")[KEY+["crop_year","yield_value"]].to_csv(REPORT/"high_yields.csv",index=False)
    df.groupby(KEY).crop_year.agg(["min","max","count"]).to_csv(REPORT/"coverage.csv")
    manifest = []
    for path in sorted((ROOT/"data").glob("*/*.csv")):
        if path.parent.name in ("raw","processed"):
            manifest.append({"file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                             "source":"User supplied" if path.parent.name=="raw" else "src/preprocessing.py"})
    pd.DataFrame(manifest).to_csv(REPORT/"manifest.csv",index=False)
    # Do not mix aggregate labels with individual crops in share denominators.
    df = df[~df.crop.str.contains("total|^other",case=False)].copy()
    recent = df[df.crop_year.between(2014,2018)]
    area = recent.groupby(KEY).area_ha.sum()
    shares = 100*area/area.groupby(level=[0,2]).transform("sum")
    rows = []
    for key,g in df.groupby(KEY):
        if key not in shares:
            continue
        stats = g[list(UNITS)].quantile([.1,.5,.9])
        rows.append(dict(state=key[0],crop=key[1],season=key[2],area_ha=area[key],
            cultivated_area_share=shares[key],reference_year=2018,years="2014–2018",
            samples=len(g),source="Supplied regional panel · provisional",status="Prototype",
            historical_median=g.yield_value.median(),soil_group_primary=g.soil_group_primary.mode()[0],
            defaults=stats.loc[.5].to_json(),low=stats.loc[.1].to_json(),high=stats.loc[.9].to_json()))
    mapping = pd.DataFrame(rows)
    mapping["rank"] = mapping.groupby(["state","season"]).area_ha.rank(method="min",ascending=False).astype(int)
    mapping.drop(columns=["defaults","low","high"]).to_csv(REF/"state_crop_mapping.csv",index=False)
    with sqlite3.connect(REF/"agriculture.sqlite") as db:
        mapping.to_sql("state_crops",db,if_exists="replace",index=False)
        db.execute("CREATE UNIQUE INDEX combo ON state_crops(state,crop,season)")
        for table,path in [("crop_requirements",REF/"crop_requirements.csv"),
                           ("crop_calendar",REF/"crop_calendar.csv"),
                           ("advisories",ROOT/"rules/crop_advisories.csv")]:
            pd.read_csv(path).to_sql(table,db,if_exists="replace",index=False)
    migrate()
    print(len(mapping),"combinations",mapping.state.nunique(),"states",mapping.crop.nunique(),"crops")

if __name__=="__main__":
    main()
