"""Seasonal screening only. Inputs must describe the same time period."""
def screen(w, area):
    etc = w.etc_mm if w.etc_mm is not None else w.kc*w.et0_mm
    net = max(0.,etc-w.effective_rain_mm-w.usable_storage_mm)
    gross = net*100/w.efficiency_pct
    volume = gross*area*10
    cost = volume*w.cost_per_m3
    return dict(etc_mm=etc,net_mm=net,gross_mm=gross,volume_m3=volume,cost_inr=cost,
                shortfall_m3=max(0.,volume-w.available_m3),over_budget_inr=max(0.,cost-w.budget_inr),
                feasible=volume<=w.available_m3 and cost<=w.budget_inr)
