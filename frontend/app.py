"""Streamlit keeps navigation and selections here. The API owns all predictions."""
import os
import sys
from pathlib import Path
import requests
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    from frontend import views
    st.set_page_config(page_title="Crop-Sathi",page_icon="🌱",layout="wide",initial_sidebar_state="collapsed")
API = os.getenv("API_BASE_URL","").rstrip("/")
S = st.session_state
PAGES = ["Crop Recommendations","Yield Prediction","Optimization & Advisory"]

@st.cache_resource
def _local_client():
    from fastapi.testclient import TestClient
    from backend.main import app
    return TestClient(app)

def api(route, payload=None, **params):
    headers = {"Authorization": "Bearer " + S.token} if S.get("token") else {}
    method = "POST" if payload is not None else "GET"
    try:
        if API:
            response = requests.request(method,API+route,headers=headers,json=payload,params=params,timeout=30)
        else:
            response = _local_client().request(method,route,headers=headers,json=payload,params=params)
        if 200 <= response.status_code < 300:
            return response.json()
        if response.status_code == 401 and S.get("token"):
            S.clear()
            S.notice = "Session expired. Please log in again."
            st.rerun()
        detail = response.json().get("detail")
        if isinstance(detail,list):
            detail = " · ".join(str(d["loc"][-1])+" — "+d["msg"] for d in detail)
        st.error(detail or "Service unavailable")
    except (ValueError,requests.RequestException):
        st.error("Cannot reach Crop-Sathi. Check the API address and backend service.")
    st.stop()

def go(index):
    S.pop("show_admin", None)
    S.page=index

def select(item):
    if S.get("selection")!=item:
        S.selection=item
        S.pop("last",None)
        S.pop("draft",None)

def source(url):
    return f"[Source]({url})"

def render_guidance(data):
    fields = data["fields"]
    status = {"general_partial":"Partial general guidance", "regional_partial":"Partial regional calendar",
              "research_pending":"Research pending"}[data["status"]]
    st.subheader("Growing conditions · "+data["crop"])
    st.caption(f"{data['state']} / {data['season']}  ·  {status} in the reference file  ·  Local validation required")
    st.info(data["notice"])
    st.markdown("   |   ".join(f"[{name}]({url})" for name,url in data["resources"].items()))

    def show(key):
        field = fields.get(key)
        if not field:
            return
        with st.container(key="row_"+key):
            label, details = st.columns([1, 2.6])
            label.markdown(f"**{field['label']}**")
            if not field["entries"]:
                details.caption(field["message"])
            for entry in field["entries"]:
                details.markdown(entry["value"]+"  \u00b7  "+source(entry["source"]))
                details.caption(entry["scope"])
                if entry["note"]:
                    details.caption(entry["note"])

    with st.container(key="section_conditions"):
        st.subheader("Water, climate and soil")
        for key in ("water","surface","temperature","heat","annual_rainfall","seasonal_rainfall","soil","ph"):
            show(key)
    with st.container(key="section_calendar"):
        st.subheader("Crop calendar")
        show("sowing")
        show("harvest")
        show("irrigation_stages")
        show("practices")


def explorer():
    states = api("/states")
    a,b = st.columns(2)
    state = a.selectbox("State",states,index=states.index(S.get("region","Madhya Pradesh")))
    options = api("/options",state=state)
    seasons = sorted({r["season"] for r in options})
    if not seasons:
        S.pop("selection",None)
        st.info("No supported records for this state. Choose another state.")
        return
    default = S.get("season_choice") if state==S.get("region") else "Kharif"
    choices = seasons+["All seasons"]
    season = b.selectbox("Season",choices,index=choices.index(default) if default in choices else 0)
    S.region,S.season_choice=state,season
    rows = [r for r in options if season=="All seasons" or r["season"]==season]
    st.subheader(f"Suggested crops for {state}")
    st.caption("Ranked within each season by share of listed individual crop area, 2014–2018. Provisional data.")
    keys = [dict(state=state,crop=r["crop"],season=r["season"]) for r in rows]
    if S.get("selection") not in keys:
        select(keys[0])
    top = rows[:3] if season!="All seasons" else [r for r in rows if r["rank"]==1][:3]
    for i,r in enumerate(top):
        key=keys[rows.index(r)]
        with st.container(key=f"section_crop{i}"):
            choice, share = st.columns([3,2],vertical_alignment="center")
            photo = ROOT / "frontend/static/images" / (r["crop"].lower()+".jpg")
            if photo.is_file():
                choice.image(str(photo), width="stretch",alt=r["crop"])
            choice.button(("✓ " if key==S.selection else "")+r["crop"]+" · "+r["season"],
                      key="card"+str(key),on_click=select,args=(key,),width="stretch",
                      type="primary" if key==S.selection else "secondary")
            share.metric("Reported area share",f"{r['cultivated_area_share']:.1f}%")
            share.caption(f"Historical median · {r['historical_median']:.2f} t/ha")
    labels=[f"{r['crop']} · {r['season']} · {r['cultivated_area_share']:.1f}%" for r in rows]
    label=st.selectbox("Browse all supported crops",labels,index=keys.index(S.selection),
                       key="list"+str(S.selection)+season)
    if keys[labels.index(label)]!=S.selection:
        select(keys[labels.index(label)])
        st.rerun()
    profile=api("/conditions",**S.selection)
    with st.container(key="section_weather"):
        views.compare(profile)
    render_guidance(profile["guidance"])
    st.button("Continue to Yield Prediction →",on_click=go,args=(1,),type="primary")

LABELS={"seasonal_rain_mm":"Seasonal rainfall","temp_mean_c":"Mean temperature","rh_pct":"Relative humidity",
        "fertilizer_kg_ha":"Fertilizer","pesticide_kg_ha":"Pesticide","soil_ph":"Soil acidity",
        "soil_organic_carbon_g_kg":"Organic carbon","soil_nitrogen_g_kg":"Soil nitrogen",
        "solar_kwh_m2_day":"Solar radiation","wind_speed_m_s":"Wind speed","root_zone_wetness":"Root wetness"}

def simulator(meta):
    history=api("/conditions",**S.selection)["historical"]
    st.caption(f"Reference inputs use medians from {history['samples']} regional records through 2018. Area scales production only.")
    st.caption("Input rates are annual regional proxies. Do not use the simulator to select chemical doses.")
    mode=st.radio("Prediction mode",["Custom scenario","Historical"],horizontal=True)
    historical=mode=="Historical"
    draft=S.get("draft",{})
    values=dict(**S.selection,mode="historical" if historical else "scenario")
    with st.container(key="section_inputs"):
        st.subheader("Field & input details")
        values["area_ha"]=st.number_input("Cultivated area (ha)",min_value=0.001,value=draft.get("area_ha",1.),format="%.3f")
        def field(k):
            unit=meta["units"][k]
            values[k]=st.number_input(f"{LABELS[k]} ({unit})",value=float(draft.get(k,history["defaults"][k])),
                min_value=-60. if k=="temp_mean_c" else 0.,format="%.4f",key=str(S.selection)+k)
        for start in range(0,5,2):
            keys = list(LABELS)[start:min(start+2,5)]
            for column,k in zip(st.columns(len(keys)),keys):
                with column:
                    field(k)
        if historical:
            values["lag1_yield_t_ha"]=st.number_input("Actual previous-year yield (t/ha)",min_value=0.,value=draft.get("lag1_yield_t_ha"))
        with st.expander("Soil and additional weather"):
            soils=meta["categories"]["soil_group_primary"]
            values["soil_group_primary"]=st.selectbox("Primary soil group",soils,index=soils.index(draft.get("soil_group_primary",history["soil_group_primary"])))
            for k in list(LABELS)[5:]:
                field(k)
        S.draft=values
        if st.button("Generate prediction",type="primary",width="stretch"):
            with st.spinner("Estimating yield..."):
                S.last=(values,api("/predict",values))
    with st.container(key="section_prediction"):
        st.subheader("Yield prediction")
        if S.get("last") and S.last[0]==values:
            result=S.last[1]
            a,b=st.columns(2)
            for col,title,prefix in [(a,"Reference","reference_"),(b,"Your scenario","")]:
                col.metric(title,f"{result[prefix+'yield_t_ha']:.2f} t/ha")
                col.metric("Production",f"{result[prefix+'production_t']:.2f} t")
            diff=result["difference_pct"]
            st.write(f"Difference from reference　**{diff:+.1f}%**" if diff is not None else "Reference is zero. Percentage unavailable.")
            st.bar_chart(pd.DataFrame({"Yield (t/ha)":[result["reference_yield_t_ha"],result["yield_t_ha"]]},index=["Reference","Your scenario"]),color="#23814a",height=200)
            for warning in result["warnings"]:
                st.warning(warning)
            st.caption(f"2019 overall model MAE · {result['test_mae']:.2f} t/ha. Individual errors may be larger.")
        else:
            st.info("Set your inputs and generate a prediction to compare yields.")
        st.caption("The reference uses the same area and, in historical mode, the same prior yield. Differences do not establish cause or guarantee gains.")
    st.button("Continue to Optimization →",on_click=go,args=(2,),type="primary")

def optimization(meta):
    with st.container(key="section_problems"):
        st.caption("For nutrient guidance, select Nutrient deficiency below. Dose recommendations are unavailable.")
        st.subheader("Current problems")
        cols=st.columns(3)
        problems=[p for i,p in enumerate(meta["problems"]) if cols[i%3].checkbox(p,key=str(S.selection)+p)]
        description=st.text_input("Other problem or details",max_chars=1000,placeholder="For example, heavy rain and standing water")
        st.caption("Text matches keywords only. Check each suggested problem and stage.")
        body=dict(**S.selection,problems=problems,description=description)
        if S.get("last") and S.last[0]==S.get("draft"):
            body.update(scenario=S.last[0],area_ha=S.last[0]["area_ha"])
        if st.checkbox("Screen irrigation needs and budget"):
            st.caption("Use local estimates for the same period. This calculation does not schedule irrigation.")
            if "area_ha" not in body:
                body["area_ha"]=st.number_input("Cultivated area (ha)",min_value=.001,value=1.)
            else:
                st.write(f"Area from simulation · {body['area_ha']} ha")
            fields={"etc_mm":"Crop evapotranspiration (mm)","effective_rain_mm":"Effective rain (mm)",
                    "usable_storage_mm":"Usable soil water (mm)","efficiency_pct":"Efficiency (%)",
                    "available_m3":"Available water (m³)","cost_per_m3":"Cost (₹/m³)","budget_inr":"Budget (₹)"}
            grid=st.columns(2)
            body["water"]={k:grid[i%2].number_input(v,min_value=0.,value=None) for i,(k,v) in enumerate(fields.items())}
        submit = st.button("Find recommendations",type="primary")
    if submit:
        result=api("/optimize",body)
        for w in result["warnings"]:
            st.warning(w)
        if result["water"]:
            w=result["water"]
            st.write(f"Net {w['net_mm']:.1f} mm · Gross {w['gross_mm']:.1f} mm · {w['volume_m3']:,.1f} m³ · ₹{w['cost_inr']:,.2f}")
            if w["feasible"]:
                st.success("Within the entered water and budget limits.")
            else:
                st.warning(f"Outside limits. Water shortfall {w['shortfall_m3']:.1f} m³ · Budget gap ₹{w['over_budget_inr']:.2f}")
        st.subheader("Recommendations")
        st.caption(result["message"])
        if result["unavailable"]:
            st.info("No verified rule for "+", ".join(result["unavailable"]))
        for r in result["actions"]:
            with st.expander(r["problem"]+" / "+r["growth_stage"], expanded=True):
                st.markdown("**"+r["problem"]+"**")
                st.caption(S.selection["crop"]+" · "+r["growth_stage"]+(" · General guidance" if r["state"]=="*" else " ? "+r["state"]))
                st.write(r["recommended_action"],r["explanation"])
                st.caption(r["precautions"])
                st.markdown(source(r["source"]))


if __name__ == "__main__":
    st.html(views.HERE / "theme.css")
    if S.pop("switch_login", False):
        S.mode = "Log in"
        S.notice = "Account created. Enter your password to log in."
    if not S.get("token"):
        with st.container(horizontal_alignment="center"):
            with st.container(key="auth", width=460):
                st.html('<div class="brand">&#127793; Crop-<span>Sathi</span></div><div class="tagline">AI-powered crop yield prediction and optimization</div>')
                if S.get("notice"):
                    st.info(S.pop("notice"))
                mode = st.radio("Account", ["Create account", "Log in"], horizontal=True,
                                key="mode", label_visibility="collapsed")
                creating = mode == "Create account"
                with st.form(mode, clear_on_submit=True, border=False):
                    identifier = st.text_input("Email or phone number", value=S.get("registered", ""),
                                               max_chars=254, placeholder="you@example.com or 9876543210")
                    password = st.text_input("Password", type="password", max_chars=128,
                                             placeholder="At least 8 characters")
                    if creating:
                        confirm = st.text_input("Confirm password", type="password", max_chars=128)
                    submit = st.form_submit_button(mode, type="primary", width="stretch")
                if creating:
                    st.button("Already have an account? Log In", type="tertiary", on_click=views.login_mode, width="stretch")
                else:
                    with st.expander("Forgot password?"):
                        views.challenge(api)
                if submit:
                    if creating and password != confirm:
                        st.error("The passwords do not match.")
                        st.stop()
                    payload = dict(identifier=identifier, password=password)
                    if mode == "Create account":
                        account = api("/auth/register", payload)
                        S.registered = account["identifier"]
                        S.switch_login = True
                        st.rerun()
                    else:
                        account = api("/auth/login", payload)
                        S.clear()
                        S.token = account["token"]
                        S.account = account["identifier"]
                        S.admin = account["admin"]
                        S.verified = account["verified"]
                        st.rerun()
        st.stop()
    S.setdefault("page", 0)
    with st.sidebar:
        st.title("🌱 Crop-Sathi")
        st.caption("Crop yield prediction & optimization")
        st.text(S.account)
        views.account(api)
        if S.get("admin") and st.button("Account administration"):
            S.show_admin = True
        if st.button("Log out"):
            api("/auth/logout", {})
            S.clear()
            st.rerun()
        for i,title in enumerate(PAGES):
            st.button(f"{i+1}. {title}",on_click=go,args=(i,),type="primary" if S.page==i else "secondary",
                      width="stretch",disabled=i>0 and not S.get("selection"))
        st.image(str(Path(__file__).parent/"assets/fields.svg"),width="stretch")
    views.hero(go, PAGES)
    if S.get("admin") and S.get("show_admin"):
        views.admin_tables(api)
        st.stop()
    st.title(PAGES[S.page])
    st.caption(f"Page {S.page+1} of 3　·　Regional estimates for India")
    if S.page==0:
        explorer()
    elif S.get("selection"):
        st.success("　 /　 ".join(S.selection.values()))
        (simulator if S.page==1 else optimization)(api("/metadata"))
    else:
        st.info("Start in Crop Recommendations.")
    st.divider()
    st.caption("Research prototype · Weather uses a representative city per state. Confirm field decisions with local agricultural extension staff.")
