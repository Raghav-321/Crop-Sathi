"""Run inside the frontend service to test Compose DNS and both HTTP servers."""
import os
import requests
api=os.environ["API_BASE_URL"]
for url in ("http://localhost:8501/_stcore/health",api+"/health"):
    requests.get(url,timeout=30).raise_for_status()
session = requests.Session()
login = requests.post(api+"/auth/login", json=dict(identifier=os.environ["SMOKE_USER"],
                      password=os.environ["SMOKE_PASSWORD"]), timeout=30)
login.raise_for_status()
session.headers["Authorization"] = "Bearer " + login.json()["token"]
data=dict(state="Madhya Pradesh",crop="Rice",season="Kharif",area_ha=2,
          rainfall_mm=1000,temperature_c=25,fertilizer_kg_ha=110,pesticide_kg_ha=.3)
for payload in (data, data|dict(mode="historical",lag1_yield_t_ha=2)):
    r=session.post(api+"/predict",json=payload,timeout=30)
    r.raise_for_status()
    assert r.json()["production_t"]==2*r.json()["yield_t_ha"]
session.post(api+"/auth/logout",timeout=30).raise_for_status()
print("Frontend, API and both prediction modes passed")
