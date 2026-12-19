import numpy as np
import pandas as pd
from backend.inference import metadata,load_model,predict
from backend.schemas import Scenario
from src.feature_engineering import FEATURES,LAG,read,KEY
from src.preprocessing import DATA,DROP,TARGET
from unittest import skipUnless

def test_models():
    for mode,cols in FEATURES.items():
        assert not set(cols)&(DROP|{TARGET,"area_ha"})
        assert cols==metadata()["modes"][mode]["features"]
        assert (LAG in cols)==(mode=="historical")
        data=Scenario(state="Madhya Pradesh",crop="Rice",season="Kharif",area_ha=2,
            rainfall_mm=800,temperature_c=29,fertilizer_kg_ha=115,pesticide_kg_ha=.3,
            mode=mode,lag1_yield_t_ha=2 if mode=="historical" else None)
        result=predict(data)
        pred=load_model(mode).predict(pd.DataFrame([result["features"]],columns=cols))[0]
        assert np.isfinite(pred) and np.isclose(result["yield_t_ha"],max(0,np.expm1(pred)))
        assert result["production_t"]==2*result["yield_t_ha"]

@skipUnless(any((DATA/"processed").glob("*.csv")), "Private yield splits unavailable")
def test_lags():
    frame=pd.concat([read(split) for split in ["train","validation","test"]],ignore_index=True)
    groups=frame.groupby(KEY)
    consecutive=groups.crop_year.diff()==1
    assert np.allclose(frame.loc[consecutive,LAG],np.expm1(groups[TARGET].shift()[consecutive]),atol=.00001)
