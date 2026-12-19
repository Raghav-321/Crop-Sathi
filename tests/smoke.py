"""Run inside the frontend service to test Compose DNS and both HTTP servers."""
import os
import requests
api=os.environ["API_BASE_URL"]
for url in ("http://localhost:8501/_stcore/health",api+"/health"):
    requests.get(url,timeout=30).raise_for_status()
data=dict(state="Madhya Pradesh",crop="Rice",season="Kharif",area_ha=2,
          rainfall_mm=1000,temperature_c=25,fertilizer_kg_ha=110,pesticide_kg_ha=.3)
for payload in (data, data|dict(mode="historical",lag1_yield_t_ha=2)):
    r=requests.post(api+"/predict",json=payload,timeout=30)
    r.raise_for_status()
    assert r.json()["production_t"]==2*r.json()["yield_t_ha"]
print("Frontend, API and both prediction modes passed")
