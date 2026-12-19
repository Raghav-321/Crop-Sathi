"""The allowlist is shared by training, reference lookup and serving."""
from pathlib import Path
import pandas as pd
from src.preprocessing import TARGET

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
REPORT = ROOT / "reports"
REF = ROOT / "data/reference"
KEY = ["state_ut", "crop", "season"]
CAT = KEY + ["soil_group_primary"]
LAG = "lag1_yield_t_ha"
UNITS = dict(seasonal_rain_mm="mm", temp_mean_c="°C", rh_pct="%",
             fertilizer_kg_ha="kg/ha", pesticide_kg_ha="kg/ha", soil_ph="pH",
             soil_organic_carbon_g_kg="g/kg", soil_nitrogen_g_kg="g/kg",
             solar_kwh_m2_day="kWh/m²/day", wind_speed_m_s="m/s",
             root_zone_wetness="fraction", lag1_yield_t_ha="t/ha")
FEATURES = {"historical": CAT + list(UNITS), "scenario": CAT + list(UNITS)[:-1]}
YEARS = {"train": (2001,2016), "validation": (2017,2018), "test": (2019,2019)}

def read(split):
    df = pd.read_csv(ROOT / f"data/processed/{split}.csv")
    if not df.crop_year.between(*YEARS[split]).all() or df.duplicated(KEY+["crop_year"]).any():
        raise ValueError("Invalid year or duplicate panel key")
    if df[FEATURES["historical"]+[TARGET]].isna().any().any() or df.crop.eq("Coconut").any():
        raise ValueError("Unexpected missing data or units")
    return df.loc[df.region_type.eq("State")].reset_index(drop=True)
