"""Read-only display policy. No model feature or optimization code imports this module."""
from backend.database import query

GENERAL = "General Crop Guidance — Regional Validation Required"
UNAVAILABLE = "Data Not Available"
NOTICE = ("Verified cultivation guidelines for this specific State–Crop–Season combination are "
          "currently limited in the Crop-Sathi knowledge base. Please consult your nearest "
          "Krishi Vigyan Kendra (KVK) or State Agriculture Department for region-specific recommendations.")
RESOURCES = {
    "ICAR crop advisories": "https://icar.org.in/sites/default/files/Circulars/ICAR-En-Kharif-Agro-Advisories-for-Farmers-2025.pdf",
    "KVK directory": "https://icar.org.in/sites/default/files/Circulars/ICAR-Telephone-Directory-2026.pdf#page=162",
    "State Agriculture Departments": "https://www.india.gov.in/category/agriculture-rural-environment/subcategory/research-marketing/details/departments-of-agriculture-of-states-and-union-territories",
}
LABELS = {
    "water": "Crop water requirement", "surface": "Surface irrigation example",
    "temperature": "Temperature", "ph": "Soil pH", "soil": "Suitable soil",
    "annual_rainfall": "Annual rainfall", "sowing": "Sowing window",
    "harvest": "Harvest window", "practices": "Cultivation practices",
    "irrigation_stages": "Irrigation stages",
}
ZONES = {"Chhattisgarh":"Eastern", "Jharkhand":"Eastern", "West Bengal":"Eastern",
         "Gujarat":"Central", "Madhya Pradesh":"Central"}


def display_url(url):
    # Equivalent publisher URLs checked for HTTPS availability. Keep imported URLs intact.
    return (url.replace("https://www.agritech.tnau.ac.in/", "https://agritech.tnau.ac.in/")
            .replace("https://www.icar.gov.in/", "https://icar.org.in/")
            .replace("https://icar.gov.in/", "https://icar.org.in/")
            .replace("https://feedipedia.review.fao.org/node/753","https://www.feedipedia.org/node/753")
            .replace("https://feedipedia.review.fao.org/node/556","https://feedipedia.org/node/556"))


def interval(lo, hi, unit):
    if lo is None and hi is None:
        return None
    if lo is None:
        value = f"≤ {hi:g}"
    elif hi is None:
        value = f"≥ {lo:g}"
    elif hi == lo:
        value = f"{lo:g}"
    else:
        value = f"{lo:g}–{hi:g}"
    return f"{value} {unit}".strip()


def resolve(row, requirements, calendars, practices):
    state, crop, season = row["State"], row["Crop"], row["Season"]
    fields = {key: {"label":label, "entries":[]} for key,label in LABELS.items()}

    def add(key, value, source, scope=GENERAL, note=""):
        if not value or not source or not source.startswith("https://"):
            return
        source = display_url(source)
        if source.startswith("https://geoportal.natmo.gov.in/"):
            note = (note+" NATMO link may be unavailable. Keep certificate checks enabled.").strip()
        entry = dict(value=value, source=source, scope=scope, note=note)
        if entry not in fields[key]["entries"]:
            fields[key]["entries"].append(entry)

    # Status applies to the record as a whole. Only calendar dates have zonal provenance.
    for item in calendars:
        if (item["state"],item["crop"],item["season"]) == (state,crop,season):
            for key in ("sowing","harvest"):
                add(key,item[key],item["source"],f"State calendar · {state} · {season}")
    for key in ("sowing","harvest"):
        value = row[key+"_window"]
        if value and row["calendar_source"]:
            zone = ZONES.get(state) if (crop,season)==("Soyabean","Kharif") else None
            scope = f"ICAR {zone} Zone · {season} · June 2026 advisory" if zone else GENERAL
            add(key,value,row["calendar_source"],scope,"Confirm district timing with your KVK.")

    for key,low,high,unit,src in (
        ("water","water_min_mm","water_max_mm","mm per growing period","water_source"),
        ("temperature","temp_min_c","temp_max_c","°C","soil_climate_source"),
        ("ph","ph_min","ph_max","","soil_climate_source"),
        ("annual_rainfall","annual_rainfall_min_mm","annual_rainfall_max_mm","mm/year","soil_climate_source")
    ):
        add(key,interval(row[low],row[high],unit),row[src])
    if row["surface_example_mm"] is not None:
        add("surface",f"{row['surface_example_mm']:g} mm",row["surface_source"],
            note="Illustrative seasonal total for a surface method. Do not add it to crop water needs.")
    for key in ("soil","practices"):
        add(key,row[key],row["soil_climate_source"])

    # Only use explicitly general rows or this same state's broader context.
    mapping = {"Temperature":"temperature","Day temperature":"temperature","Soil pH":"ph",
               "Water use":"water","Annual rainfall":"annual_rainfall","Soil":"soil",
               "Rainfall":"seasonal_rainfall","Heat":"heat"}
    for r in requirements:
        key = mapping.get(r["parameter"])
        if not key or r["crop"] != crop or r["state"] not in ("*",state):
            continue
        if key not in fields:
            fields[key] = dict(label="Growing-phase rainfall" if key=="seasonal_rainfall" else "Heat threshold",entries=[])
        if fields[key]["entries"]:
            continue
        unit = "mm per growing period" if key=="water" else r["unit"] or ""
        value = r["detail"] if key=="soil" else interval(r["minimum_value"],r["maximum_value"],unit)
        note = "" if key=="soil" else r["detail"]
        if r["parameter"]=="Day temperature":
            note = "Daytime only. "+note
        if r["growth_stage"]!="Season":
            note = r["growth_stage"]+" · "+note
        scope = GENERAL if r["state"]=="*" else f"{state} reference · season unspecified"
        add(key,value,r["source"],scope,note)

    for r in practices:
        if r["crop"]!=crop or r["state"] not in ("*",state):
            continue
        scope = GENERAL if r["state"]=="*" else f"{state} reference · season unspecified"
        if r["state"]=="Mizoram" and crop=="Maize":
            if season!="Kharif":
                continue
            scope = "Mizoram · Kharif advisory"
        if (crop, r["problem"]) in {("Soyabean","Drought"), ("Wheat","High temperature")}:
            # These two curated actions describe a conditional moisture check, never a schedule.
            add("irrigation_stages",r["growth_stage"],r["source"],scope,r["problem"]+" ? "+r["recommended_action"]+" "+r["precautions"])
        add("practices",r["recommended_action"],r["source"],scope,
            r["problem"]+" · "+r["growth_stage"]+". "+r["precautions"])

    for field in fields.values():
        if not field["entries"]:
            field["message"] = UNAVAILABLE
    return dict(state=state,crop=crop,season=season,fields=fields,
                status=row["guidance_status"],local_validation_required=bool(row["local_validation_required"]),
                notice=NOTICE,resources=RESOURCES)


def for_selection(state,crop,season,requirements,calendars):
    rows = query("SELECT * FROM crop_guidance WHERE State=? AND Crop=? AND Season=?",
                 (state,crop,season))
    practices = query("""SELECT * FROM advisories WHERE crop=? AND state IN ('*',?)
                         ORDER BY state='*',problem""",(crop,state))
    if not rows:
        from src.import_guidance import COLUMNS
        empty = dict.fromkeys(COLUMNS)
        empty.update(State=state,Crop=crop,Season=season,guidance_status="research_pending",
                     local_validation_required=True)
        rows = [empty]
    return resolve(rows[0],requirements,calendars,practices)
