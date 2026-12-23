"""FastAPI converts validated Python results to JSON and documents routes at /docs."""
from fastapi import FastAPI, HTTPException
from backend import database as db, guidance
from backend.schemas import Scenario, Advice, Prediction
from backend.inference import metadata,load_model,predict
from backend.optimize import optimize,KEYWORDS

app = FastAPI(title="Crop-Sathi",version="1.0")

from fastapi import APIRouter, Depends
from backend import auth

app.include_router(auth.router)
protected = APIRouter(dependencies=[Depends(auth.require_session)])

@app.get("/health")
def health():
    db.query("SELECT 1 FROM state_crops LIMIT 1")
    metadata()
    for mode in ("scenario","historical"):
        load_model(mode)
    return {"status":"ok"}

@protected.get("/metadata")
def model_info():
    return dict(**metadata(),problems=list(KEYWORDS))

@protected.get("/states")
def states():
    supported = [r["state"] for r in db.query("SELECT DISTINCT state FROM state_crops")]
    return sorted(set(supported)|{"Rajasthan"})

@protected.get("/crops")
@protected.get("/options")
def options(state:str,season:str|None=None):
    if state not in states():
        raise HTTPException(422,"Unknown state")
    return db.query("""SELECT state,crop,season,cultivated_area_share,rank,samples,years,
                      historical_median,status,source FROM state_crops
                      WHERE state=? AND (? IS NULL OR season=?) ORDER BY season,rank,crop""",
                      (state,season,season))

@protected.get("/conditions")
@protected.get("/crop-profile")
def profile(state:str,crop:str,season:str):
    row = db.lookup(state,crop,season)
    req = db.requirements(state,crop)
    calendar = db.query("SELECT * FROM crop_calendar WHERE state=? AND crop=? AND season=?",(state,crop,season))
    practices = db.query("SELECT DISTINCT growth_stage,recommended_action,source,problem FROM advisories WHERE crop=? AND state IN ('*',?)",(crop,state))
    row["defaults"].pop("lag1_yield_t_ha")
    display = guidance.for_selection(state,crop,season,req,calendar)
    return dict(guidance=display,historical=row,requirements=req,calendar=calendar,practices=practices,missing=db.MISSING)

# FastAPI reads the annotated request body and returns 422 before inference on bad inputs.
@protected.post("/predict",response_model=Prediction)
def prediction(data:Scenario):
    return predict(data)

@protected.post("/optimize")
def advice(data:Advice):
    return optimize(data)

app.include_router(protected)
