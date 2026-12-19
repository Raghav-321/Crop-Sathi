import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score
from sklearn.inspection import permutation_importance
from src.feature_engineering import REPORT, TARGET

def metrics(y, pred):
    z = np.maximum(pred, 0)
    a,b = np.expm1(y), np.expm1(z)
    return dict(n=len(y), mae=mean_absolute_error(a,b), rmse=root_mean_squared_error(a,b),
                r2=r2_score(a,b) if len(y)>1 and np.ptp(a)>0 else None,
                log_mae=mean_absolute_error(y,z), log_rmse=root_mean_squared_error(y,z))

def breakdown(df, pred, mode, split, name):
    for col in ["crop","state_ut"]:
        for key, group in df.groupby(col):
            yield dict(mode=mode,split=split,model=name,by=col,group=key,
                       **metrics(group[TARGET],pred[group.index]))

def plots(model, x, y, pred, mode):
    imp = permutation_importance(model,x,y,n_repeats=3,random_state=42,
                                 scoring="neg_mean_absolute_error")
    s = pd.Series(imp.importances_mean,index=x.columns).sort_values()
    s.to_csv(REPORT/f"{mode}_importance.csv")
    fig,axes = plt.subplots(1,2,figsize=(13,5),layout="constrained")
    a,b = np.expm1(y),np.expm1(pred)
    axes[0].scatter(a,b,s=9,alpha=.5,color="#176c40")
    axes[0].plot([0,max(a)],[0,max(a)],"--",color="gray")
    axes[0].set(xlabel="Actual (t/ha)",ylabel="Prediction (t/ha)",title=f"2019 · {mode}")
    s.plot.barh(ax=axes[1],color="#258648",title="Increase in log MAE after permutation")
    fig.savefig(REPORT/f"figures/{mode}.png",dpi=140)
    plt.close(fig)
