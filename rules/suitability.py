def compare(values, requirements):
    fields = {"Rainfall":"seasonal_rain_mm","Temperature":"temp_mean_c","Soil pH":"soil_ph"}
    warnings = []
    for r in requirements:
        key = fields.get(r["parameter"])
        lo,hi = r["minimum_value"],r["maximum_value"]
        if key in values and lo is not None and hi is not None and lo<hi:
            if not lo<=values[key]<=hi:
                warnings.append(f"{r['parameter']} outside broad reference {lo:g}–{hi:g} {r['unit']}.")
    return warnings
