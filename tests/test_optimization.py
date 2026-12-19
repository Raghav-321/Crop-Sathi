base=dict(state="Madhya Pradesh",crop="Soyabean",season="Kharif",area_ha=2)
water=dict(etc_mm=500,effective_rain_mm=100,usable_storage_mm=50,efficiency_pct=70,
           available_m3=8000,budget_inr=9000,cost_per_m3=1)

def test_water(client):
    body=base|dict(water=water)
    result=client.post("/optimize",json=body).json()["water"]
    assert result["net_mm"]==350 and result["volume_m3"]==10000 and not result["feasible"]
    exact=water|dict(available_m3=10000,budget_inr=10000)
    assert client.post("/optimize",json=base|dict(water=exact)).json()["water"]["feasible"]
    for key in ("budget_inr","available_m3","efficiency_pct"):
        assert client.post("/optimize",json=base|dict(water=water|{key:-1})).status_code==422

def test_matching(client):
    response=client.post("/optimize",json=base|dict(description="standing water and pests",problems=["Unknown"])).json()
    assert {a["problem"] for a in response["actions"]}=={"Waterlogging","Pests"}
    assert response["unavailable"]==["Unknown"]
    assert all(a["source"].startswith("https://") for a in response["actions"])
    assert client.post("/optimize",json=base|dict(problems=["Unknown"])).json()["actions"]==[]
