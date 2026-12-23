"""Presentation helpers for the existing Streamlit workflows."""
from pathlib import Path
import streamlit as st
import pandas as pd

HERE = Path(__file__).parent
S = st.session_state
HEROES = [
    ("recommendation", "Crop Recommendations", "Explore what grows in your state and season. Compare historical cultivation with published growing conditions.", "Explore crops"),
    ("home", "Predict Better. Grow Smarter.", "Estimate crop yield, compare field scenarios and plan for a more productive season with regional data from India.", "Predict yield"),
    ("optimization", "Crop Optimization & Advisory", "Check irrigation costs and find guidance for the problems you see in your crop.", "View advisory"),
]


def hero(go, pages):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.button("\U0001f331 Crop-Sathi", help="Home", type="tertiary", on_click=go, args=(0,))
        for index, label in enumerate(pages):
            st.button(label, on_click=go, args=(index,), disabled=index>0 and not S.get("selection"),
                      type="primary" if index==S.page and not S.get("show_admin") else "secondary")
        if S.get("admin") and st.button("Admin panel", icon=":material/admin_panel_settings:"):
            S.show_admin = True
    if S.get("admin") and S.get("show_admin"):
        return
    photo, title, intro, action = HEROES[S.page]
    st.html(f"""<section class="landscape {photo}" style="background-image:url('app/static/images/{photo}_hero.jpg')">
        <b>Crop-Sathi &nbsp; / &nbsp; India</b><strong>{title}</strong><p>{intro}</p>
        <a href="#workspace">{action} &nbsp; <span>↓</span></a></section>
        <div id="workspace"></div>""")


def compare(profile):
    history = profile["historical"]
    scenario = S.get("draft")
    values = scenario or history["defaults"]
    st.subheader("Weather & field conditions")
    st.caption(("Your simulator inputs" if scenario else "Regional medians through 2018") +
               " compared with broad published ranges. These are not live measurements or suitability scores.")
    rows = []
    for parameter, key, unit in [("Temperature","temp_mean_c","°C"), ("Rainfall","seasonal_rain_mm","mm"),
                                 ("Humidity","rh_pct","%"), ("Soil pH","soil_ph","")]:
        value = values.get(key)
        bounds = [r for r in profile["requirements"] if r["parameter"] == parameter
                  and r["minimum_value"] is not None and r["maximum_value"] is not None
                  and r["minimum_value"] < r["maximum_value"]]
        current = f"{value:.2f} {unit}" if value is not None else "Unavailable"
        if not bounds:
            rows.append([parameter,current,"No comparable range","—"])
        for row in bounds:
            lo, hi = row["minimum_value"], row["maximum_value"]
            status = "—" if value is None else ("Within range" if lo <= value <= hi else "Outside range")
            rows.append([parameter,current,f"{lo:g}–{hi:g} {unit}",status])
    st.dataframe([dict(zip(["Condition","Value","Reference","Status"], r)) for r in rows], hide_index=True)
    st.caption("Soil group · " + str(values.get("soil_group_primary", history.get("soil_group_primary","Unavailable"))))


def login_mode():
    S.mode = "Log in"


def challenge(api, verify=False):
    name = S.account if verify else st.text_input("Account email or phone")
    if st.button("Send verification code" if verify else "Send reset code"):
        st.info(api("/auth/send-code", dict(identifier=name))["message"])
    with st.form("challenge", clear_on_submit=True):
        data = dict(identifier=name, code=st.text_input("One-time code", type="password"))
        if not verify:
            data["password"] = st.text_input("New password", type="password", max_chars=128)
        if st.form_submit_button("Verify account" if verify else "Reset password"):
            api("/auth/confirm", data)
            if verify:
                S.verified = True
                st.rerun()
            st.success("Password changed. Log in with your new password.")


def account(api):
    if S.get("verified"):
        st.caption("✓ Verified account")
    else:
        with st.expander("Verify contact"):
            challenge(api, True)


def admin_tables(api):
    st.title("Account administration")
    st.caption("All times are shown in India Standard Time (IST).")
    st.button("Refresh activity", icon=":material/refresh:")
    page = S.get("activity_page", 0)
    records = api("/auth/admin", page=page)
    users = pd.DataFrame(records["users"])
    activity = pd.DataFrame(records["activity"])
    for frame, fields in [(users, ("created_at", "last_login")), (activity, ("occurred_at",))]:
        for field in fields:
            if field in frame:
                frame[field] = (pd.to_datetime(frame[field], utc=True).dt.tz_convert("Asia/Kolkata")
                                .dt.strftime("%d %b %Y, %H:%M:%S").fillna("Never"))
    users["verified"] = users["verified"].map({1:"Yes", 0:"No"})
    a, b, c = st.columns(3)
    a.metric("Registered users", len(users))
    b.metric("Users who logged in", int((users["last_login"] != "Never").sum()))
    c.metric("Recorded events", records["activity_count"])
    columns = {"id":"ID", "identifier":"Email or phone", "created_at":"Registered",
               "verified":"Verified", "last_login":"Last login", "user_id":"User ID",
               "event":"Activity", "occurred_at":"Time"}
    with st.container(key="section_users"):
        st.subheader("Registered users")
        search = st.text_input("Search by email or phone").strip()
        matches = users["identifier"].str.contains(search, case=False, regex=False)
        st.dataframe(users[matches].rename(columns=columns), hide_index=True, width="stretch")
    with st.container(key="section_activity"):
        st.subheader("Activity history")
        if activity.empty:
            st.info("No events on this page.")
        else:
            st.dataframe(activity.rename(columns=columns), hide_index=True, width="stretch")
        if records["activity_count"] > 200 or page:
            with st.container(horizontal=True):
                if st.button("Newer events", disabled=page == 0):
                    S.activity_page = page - 1
                    st.rerun()
                if st.button("Older events", disabled=(page+1)*200 >= records["activity_count"]):
                    S.activity_page = page + 1
                    st.rerun()
