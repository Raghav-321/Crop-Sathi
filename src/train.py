"""Run from the repository root with python -m src.train."""
import json
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from catboost import CatBoostRegressor
from xgboost import XGBRegressor
from lightgbm import LGBMRegressor
from src.feature_engineering import CAT, FEATURES, LAG, MODELS, REPORT, TARGET, UNITS, YEARS, read
from src.evaluate import metrics, plots, breakdown

def candidates():
    def encoded(model):
        return make_pipeline(ColumnTransformer([
            ("categories", OneHotEncoder(handle_unknown="ignore",sparse_output=False),CAT)
        ], remainder=StandardScaler()),model)
    yield "Ridge", encoded(Ridge(alpha=1))
    yield "RandomForest", encoded(RandomForestRegressor(n_estimators=80,min_samples_leaf=2,n_jobs=3,random_state=42))
    for depth in (5,8):
        options = dict(n_estimators=350,learning_rate=.065,max_depth=depth,n_jobs=3,random_state=42)
        yield f"XGBoost-{depth}",encoded(XGBRegressor(**options))
        yield f"LightGBM-{depth}",encoded(LGBMRegressor(**options,verbosity=-1))
        yield f"CatBoost-{depth}",CatBoostRegressor(iterations=350,depth=depth,learning_rate=.065,
            thread_count=3,random_seed=42,cat_features=CAT,verbose=False,allow_writing_files=False)

def main():
    train,val = read("train"),read("validation")
    full = pd.concat([train,val],ignore_index=True)
    scores,groups,winners = [],[],{}
    info = dict(version="regional-2018-v1",years=YEARS,target=TARGET,units=UNITS,
                categories={c:sorted(full[c].unique().tolist()) for c in CAT},
                limitations="Regional proxy inputs. Source labels and units require independent verification.",
                modes={})
    def record(mode,split,name,data,pred):
        pred = np.maximum(0,np.asarray(pred,dtype=float))
        result = metrics(data[TARGET],pred)
        scores.append(dict(mode=mode,split=split,model=name,**result))
        groups.extend(breakdown(data,pred,mode,split,name))
        print(mode,split,name,result["mae"],flush=True)
        return result

    for mode,cols in FEATURES.items():
        if mode=="historical":
            record(mode,"validation","Previous year",val,np.log1p(val[LAG]))
        best = float("inf")
        for name,model in candidates():
            model.fit(train[cols],train[TARGET])
            pred = model.predict(val[cols])
            score = record(mode,"validation",name,val,pred)
            if score["mae"] < best:
                best = score["mae"]
                winners[mode] = name,model,score
    # Lock both choices before loading any test labels.
    test = read("test")
    record("historical","test","Previous year",test,np.log1p(test[LAG]))
    for mode,(name,model,score) in winners.items():
        cols = FEATURES[mode]
        model.fit(full[cols],full[TARGET])
        joblib.dump(model,MODELS/f"{mode}.joblib",compress=3)
        pred = np.maximum(0,model.predict(test[cols]))
        result = record(mode,"test",name,test,pred)
        info["modes"][mode] = dict(model=name,features=cols,validation=score,test=result,
            encoding="native CatBoost" if name.startswith("Cat") else "one-hot + standardized numeric",
            ranges={c:[float(full[c].min()),float(full[c].max())] for c in cols if c in UNITS})
        plots(model,test[cols],test[TARGET],pred,mode)
    (MODELS/"metadata.json").write_text(json.dumps(info,indent=2,allow_nan=False),encoding="utf8")
    pd.DataFrame(scores).to_csv(REPORT/"model_metrics.csv",index=False)
    pd.DataFrame(groups).to_csv(REPORT/"group_metrics.csv",index=False)

if __name__=="__main__":
    main()
