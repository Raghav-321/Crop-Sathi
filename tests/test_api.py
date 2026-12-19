import pytest
from backend import inference

selection = dict(state="Madhya Pradesh",crop="Rice",season="Kharif")
example = dict(**selection,area_ha=5,rainfall_mm=1180,temperature_c=28.5,
               fertilizer_kg_ha=180,pesticide_kg_ha=3)

def test_routes(client):
    assert client.get("/health").json()["status"]=="ok"
    assert len(client.get("/states").json())==28
    assert client.get("/crops",params={"state":"Rajasthan"}).json()==[]
    assert client.get("/metadata").status_code==200
    for route in ["/conditions","/crop-profile"]:
        result=client.get(route,params=selection).json()
        assert result["requirements"] and result["calendar"]
    assert client.get("/options",params={"state":"Madhya Pradesh","season":"' OR 1=1 --"}).json()==[]

@pytest.mark.parametrize("change",[dict(area_ha=0),dict(rainfall_mm=-1),dict(rh_pct=101),
    dict(crop="Coconut"),dict(state="Unknown"),dict(mode="historical"),dict(lag1_yield_t_ha=5),
    dict(soil_ph=15),dict(temperature_c="NaN"),dict(production_t=1)])
def test_invalid(client, change):
    assert client.post("/predict",json=example|change).status_code==422

def test_missing_model(client, tmp_path,monkeypatch):
    inference.metadata()
    inference.load_model.cache_clear()
    monkeypatch.setattr(inference,"MODELS",tmp_path)
    assert client.post("/predict",json=example).status_code==503

def test_area(client):
    a=client.post("/predict",json=example).json()
    b=client.post("/predict",json=example|dict(area_ha=10)).json()
    assert a["yield_t_ha"]==b["yield_t_ha"]
    assert a["production_t"]*2==b["production_t"]
    assert "soil_ph" in a["defaulted"]
