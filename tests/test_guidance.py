import csv
import shutil
import sqlite3
from collections import Counter
from contextlib import nullcontext

import pytest

from backend.guidance import GENERAL, LABELS, NOTICE, UNAVAILABLE, resolve
from backend.main import profile
from frontend import app as ui
from src.import_guidance import CSV, DB, COLUMNS, KEY, migrate, normalize

CHOICE = ("Chhattisgarh","Soyabean","Kharif")


def records():
    with CSV.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def test_migration(tmp_path):
    database = tmp_path/"copy.sqlite"
    shutil.copyfile(DB,database)
    with sqlite3.connect(database) as db:
        db.execute("DROP TABLE crop_guidance")
    assert migrate(database=database)==migrate(database=database)==951
    duplicate = tmp_path/"duplicate.csv"
    data = records()
    with duplicate.open("w",encoding="utf8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(data+[dict(data[0],**{"No.":"952"})])
    with pytest.raises(ValueError,match="Duplicate"):
        migrate(duplicate,database)
    with sqlite3.connect(database) as db:
        with pytest.raises(sqlite3.IntegrityError,match="State"):
            db.execute('INSERT INTO crop_guidance ("No.",State,Crop,Season,local_validation_required) VALUES (952,?,?,?,1)',CHOICE)
        assert db.execute("SELECT COUNT(*) FROM crop_guidance").fetchone()[0]==951


class RenderCheck:
    """Capture each field rendered by the real UI function without starting 951 browsers."""
    def __init__(self):
        self.output=[]
    def markdown(self,value):
        self.output.append(value)
    caption=info=subheader=markdown
    def divider(self):
        pass
    def columns(self,widths):
        return [self]*len(widths)
    def container(self,**kwargs):
        return nullcontext()


def test_all_keys_and_rendering(client, monkeypatch):
    data=records()
    expected={tuple(r[k] for k in KEY) for r in data}
    with sqlite3.connect(DB) as db:
        db.row_factory=sqlite3.Row
        rows=db.execute("SELECT * FROM crop_guidance").fetchall()
        assert sorted(normalize(dict(r)) for r in rows)==sorted(normalize(r) for r in data)
        assert expected=={tuple(r) for r in db.execute("SELECT state,crop,season FROM state_crops")}
    assert len(expected)==951
    statuses=Counter()
    render=RenderCheck()
    monkeypatch.setattr(ui,"st",render)
    for state,crop,season in sorted(expected):
        params=dict(state=state,crop=crop,season=season)
        res=client.get("/conditions",params=params)
        assert res.status_code==200
        g=res.json()["guidance"]
        assert all(g[k]==v for k,v in params.items())
        assert g["local_validation_required"] and g["notice"]==NOTICE
        statuses[g["status"]]+=1
        render.output.clear()
        ui.render_guidance(g)
        body="\n".join(render.output)
        assert NOTICE in body and "None" not in body and "NaN" not in body
        assert LABELS.keys() <= g["fields"].keys()
        for field in g["fields"].values():
            assert field["label"] in body
            if not field["entries"]:
                assert field["message"]==UNAVAILABLE and UNAVAILABLE in body
            for entry in field["entries"]:
                assert entry["value"] and entry["value"] in body
                assert entry["source"].startswith("https://") and entry["source"] in body
                assert entry["scope"] in body
    assert statuses==dict(research_pending=418,general_partial=528,regional_partial=5)


def test_exact_soyabean(client):
    g=profile(*CHOICE)["guidance"]
    f=g["fields"]
    assert f["water"]["entries"][0]["value"]=="450–700 mm per growing period"
    assert f["temperature"]["entries"][0]["value"]=="26.5–30 °C"
    assert f["ph"]["entries"][0]["value"]=="6–7.5"
    assert f["soil"]["entries"][0]["scope"]==GENERAL
    assert f["surface"]["message"]==f["harvest"]["message"]==UNAVAILABLE
    assert "Eastern Zone" in f["sowing"]["entries"][0]["scope"]
    assert f["sowing"]["entries"][0]["value"].startswith("15–30 June")
    assert f["annual_rainfall"]["entries"][0]["scope"]==GENERAL
    mp=profile("Madhya Pradesh","Soyabean","Kharif")["guidance"]["fields"]
    assert mp["sowing"]["entries"][0]["scope"].startswith("State calendar")
    assert "Central Zone" in mp["sowing"]["entries"][1]["scope"]
    for crop in ("Soybean","Soyabean' OR 1=1 --","Coconut"):
        assert client.get("/conditions",params=dict(state=CHOICE[0],crop=crop,season=CHOICE[2])).status_code==422


def test_partial_empty_and_complete(monkeypatch):
    data=profile("Andhra Pradesh","Arecanut","Kharif")["guidance"]
    assert all(v["message"]==UNAVAILABLE for v in data["fields"].values())
    surface=profile("Chhattisgarh","Urad","Kharif")["guidance"]["fields"]
    assert surface["surface"]["entries"][0]["value"]=="280 mm"
    assert surface["water"]["message"]==UNAVAILABLE
    # Synthetic fixture only. It never enters SQLite or the production UI.
    row=dict(zip(COLUMNS,normalize(next(r for r in records() if r["No."]=="174"))))
    row.update(harvest_window="test harvest",annual_rainfall_min_mm=1,annual_rainfall_max_mm=2,
               surface_example_mm=3,surface_source="https://example.org/test")
    action=dict(crop=CHOICE[1],state="*",problem="Drought",growth_stage="test stage",
                recommended_action="test action",source="https://example.org/test",precautions="test")
    full=resolve(row,[],[],[action])
    assert all(v["entries"] for v in full["fields"].values())
    render=RenderCheck()
    monkeypatch.setattr(ui,"st",render)
    ui.render_guidance(full)
    assert UNAVAILABLE not in "\n".join(render.output)
    row["calendar_source"]=None
    assert resolve(row,[],[],[])["fields"]["sowing"]["message"]==UNAVAILABLE


def test_guidance_is_independent_of_inference(client, monkeypatch,tmp_path):
    from backend import database
    temp=tmp_path/"app.sqlite"
    shutil.copyfile(DB,temp)
    monkeypatch.setattr(database,"DB",temp)
    payload=dict(state=CHOICE[0],crop=CHOICE[1],season=CHOICE[2],area_ha=1,
                 temperature_c=26,rainfall_mm=700,fertilizer_kg_ha=120,pesticide_kg_ha=.3)
    before=client.post("/predict",json=payload)
    with sqlite3.connect(temp) as db:
        db.execute("DELETE FROM crop_guidance")
    after=client.post("/predict",json=payload)
    assert before.status_code==after.status_code==200 and before.json()==after.json()
    assert profile(*CHOICE)["guidance"]["status"]=="research_pending"
