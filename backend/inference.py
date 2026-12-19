import json
from functools import lru_cache
import joblib
import numpy as np
import pandas as pd
from fastapi import HTTPException
from src.feature_engineering import FEATURES, MODELS, LAG
from backend.database import lookup, requirements
from rules.suitability import compare

@lru_cache
def metadata():
    try:
        return json.loads((MODELS/"metadata.json").read_text(encoding="utf8"))
    except (OSError,ValueError) as exc:
        raise HTTPException(503,"Model metadata unavailable") from exc

@lru_cache
def load_model(mode):
    # Mode comes from our two allowed values. Never load a user-supplied path.
    if mode not in FEATURES:
        raise HTTPException(422,"Unknown mode")
    try:
        return joblib.load(MODELS/f"{mode}.joblib")
    except Exception as exc:
        raise HTTPException(503,"Model unavailable. Check the trusted artifact and versions.") from exc

def predict(data):
    row = lookup(data.state,data.crop,data.season)
    meta = metadata()
    config = meta["modes"][data.mode]
    cols = FEATURES[data.mode]
    if cols!=config["features"]:
        raise HTTPException(503,"Incompatible model metadata")
    base = dict(state_ut=data.state,crop=data.crop,season=data.season,
                soil_group_primary=row["soil_group_primary"],**row["defaults"])
    if data.mode=="historical":
        base[LAG] = data.lag1_yield_t_ha
    else:
        base.pop(LAG)
    provided = data.model_dump(exclude_none=True)
    custom = {c:provided.get(c,base[c]) for c in cols}
    if custom["soil_group_primary"] not in meta["categories"]["soil_group_primary"]:
        raise HTTPException(422,"Unknown soil group")
    warnings = compare(custom,requirements(data.state,data.crop))
    if row["samples"]<5:
        warnings.append("Fewer than five historical observations for this selection.")
    for c,(lo,hi) in config["ranges"].items():
        if not lo<=custom[c]<=hi:
            warnings.append(f"{c} outside training range {lo:g}–{hi:g}.")
        elif c in ("temp_mean_c","seasonal_rain_mm","rh_pct") and not row["low"][c]<=custom[c]<=row["high"][c]:
            warnings.append(f"{c} outside the middle 80% of local historical values.")
    frame = pd.DataFrame([base,custom],columns=cols)
    if frame.isna().any().any():
        raise HTTPException(503,"Reference features incomplete")
    model = load_model(data.mode)
    try:
        estimates = np.expm1(np.asarray(model.predict(frame),dtype=float))
    except (ValueError,KeyError) as exc:
        raise HTTPException(503,"Model feature mismatch") from exc
    if not np.isfinite(estimates).all():
        raise HTTPException(503,"Invalid estimate")
    ref,value = np.maximum(0,estimates)
    return dict(yield_t_ha=value,production_t=value*data.area_ha,
                reference_yield_t_ha=ref,reference_production_t=ref*data.area_ha,
                difference_pct=100*(value/ref-1) if ref else None,
                warnings=warnings,features=custom,defaulted=[c for c in cols[3:] if c not in provided],
                model_version=meta["version"],mode=data.mode,test_mae=config["test"]["mae"],
                limitations=meta["limitations"])
