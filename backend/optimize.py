import re
from backend.database import lookup,query,requirements,MISSING
from rules.irrigation import screen
from backend.guidance import display_url
from rules.suitability import compare

KEYWORDS = {"Excess rainfall":"heavy rain|excess rain|flood","Insufficient rainfall":"low rain|insufficient rain|rainfall deficit",
            "Waterlogging":"waterlog|standing water|poor drainage","Drought":"drought|dry spell",
            "High temperature":"heat|high temperature","Low temperature":"frost|cold|low temperature",
            "Excess fertilizer":"excess fertilizer|too much fertilizer","Nutrient deficiency":"nutrient deficiency|low fertility",
            "Pests":"pest|insect","Soil problems":"soil|ph mismatch","Other":"other"}

def optimize(data):
    lookup(data.state,data.crop,data.season)
    problems = set(data.problems)
    for problem,pattern in KEYWORDS.items():
        if re.search(r"\b(?:"+pattern+")",data.description,re.I):
            problems.add(problem)
    if data.description and not problems:
        problems.add("Other")
    rules = query("""SELECT * FROM advisories WHERE crop IN ('*',?) AND state IN ('*',?)
                     ORDER BY crop='*', problem""",(data.crop,data.state))
    matches = [dict(r,source=display_url(r["source"])) for r in rules if r["problem"] in problems]
    return dict(actions=matches,identified=sorted(problems),
                unavailable=sorted(problems-{r["problem"] for r in matches}),
                message=MISSING if not matches else "Check crop stage and local guidance before acting.",
                warnings=compare(data.scenario.model_dump(exclude_none=True),requirements(data.state,data.crop))
                         if data.scenario else [],
                water=screen(data.water,data.area_ha) if data.water else None)
