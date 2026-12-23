from streamlit.testing.v1 import AppTest
import requests

def test_flow(client, monkeypatch):
    monkeypatch.setenv("API_BASE_URL", "http://testserver")
    def request(method,url,**kwargs):
        kwargs.pop("timeout")
        return client.request(method,"/"+url.split("/",3)[3],**kwargs)
    monkeypatch.setattr(requests,"request",request)
    ui=AppTest.from_file("../frontend/app.py",default_timeout=60).run()
    def click(label):
        assert not ui.exception
        next(b for b in ui.button if label in b.label).click().run()
        assert not ui.exception and not ui.error
    ui.text_input[0].input("9876543210")
    ui.text_input[1].input("test-password")
    ui.text_input[2].input("test-password")
    click("Create account")
    ui.text_input[1].input("test-password")
    click("Log in")
    assert not any(b.label == "Admin panel" for b in ui.button)
    assert ui.title[0].value == "Crop Recommendations"
    assert any(h.value == "Crop calendar" for h in ui.subheader)
    click("Rice · Kharif")
    ui.selectbox[0].select("Chhattisgarh").run()
    ui.selectbox[1].select("Kharif").run()
    crop=ui.selectbox[2]
    crop.select(next(x for x in crop.options if x.startswith("Soyabean"))).run()
    assert not ui.exception
    assert any("Eastern Zone" in item.value for item in ui.caption)
    assert any("15–30 June" in item.value for item in ui.markdown)
    click("Small millets")
    assert any("Research pending" in item.value for item in ui.caption)
    assert not any("Eastern Zone" in item.value for item in ui.caption)
    click("Continue to Yield")
    assert ui.title[0].value == "Yield Prediction"
    click("Generate prediction")
    assert len(ui.metric)==4
    click("Continue to Optimization")
    assert ui.title[0].value == "Optimization & Advisory"
    assert not any(h.value.startswith(("Growing conditions", "Crop calendar", "Weather & field conditions")) for h in ui.subheader)
    next(c for c in ui.checkbox if c.label=="Pests").check().run()
    click("Find recommendations")
    assert any("Inspect plants" in m.value for m in ui.markdown)


def test_admin_dashboard(client, monkeypatch):
    from backend import auth
    from contextlib import closing
    monkeypatch.delenv("CROP_ADMIN_ID", raising=False)
    with closing(auth.database()) as db, db:
        db.execute("UPDATE users SET administrator=1 WHERE id=1")
    monkeypatch.setenv("API_BASE_URL", "http://testserver")
    def request(method, url, **kwargs):
        kwargs.pop("timeout")
        return client.request(method, "/" + url.split("/",3)[3], **kwargs)
    monkeypatch.setattr(requests, "request", request)
    ui = AppTest.from_file("../frontend/app.py", default_timeout=60).run()
    ui.radio[0].set_value("Log in").run()
    ui.text_input[0].input("fixture@example.org")
    ui.text_input[1].input("test-password")
    for label in ("Log in", "Admin panel", "Refresh activity"):
        next(b for b in ui.button if b.label == label).click().run()
        assert not ui.exception and not ui.error
    assert len(ui.dataframe) == 2
    assert ui.dataframe[0].value["Email or phone"].iloc[0] == "fixture@example.org"
    assert "login" in ui.dataframe[1].value["Activity"].values
