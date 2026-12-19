from streamlit.testing.v1 import AppTest
import requests

def test_flow(client, monkeypatch):
    def request(method,url,**kwargs):
        kwargs.pop("timeout")
        return client.request(method,"/"+url.split("/",3)[3],**kwargs)
    monkeypatch.setattr(requests,"request",request)
    ui=AppTest.from_file("../frontend/app.py",default_timeout=60).run()
    def click(label):
        assert not ui.exception
        next(b for b in ui.button if label in b.label).click().run()
        assert not ui.exception and not ui.error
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
    click("Generate prediction")
    assert len(ui.metric)==4
    click("Continue to Optimization")
    next(c for c in ui.checkbox if c.label=="Pests").check().run()
    click("Find recommendations")
    assert any("Inspect plants" in m.value for m in ui.markdown)
