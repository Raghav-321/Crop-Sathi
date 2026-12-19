from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator, AliasChoices

Nonnegative = Annotated[float,Field(ge=0,le=1e10)]
Area = Annotated[float,Field(gt=0,le=1e8)]

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False,str_strip_whitespace=True)

class Selection(Input):
    state: str
    crop: str
    season: str

class Scenario(Selection):
    mode: Literal["historical","scenario"]="scenario"
    area_ha: Area
    seasonal_rain_mm: Nonnegative = Field(validation_alias=AliasChoices("seasonal_rain_mm","rainfall_mm"))
    temp_mean_c: float = Field(ge=-60,le=65,validation_alias=AliasChoices("temp_mean_c","temperature_c"))
    fertilizer_kg_ha: Nonnegative
    pesticide_kg_ha: Nonnegative
    rh_pct: float | None = Field(None,ge=0,le=100)
    soil_ph: float | None = Field(None,ge=0,le=14)
    soil_group_primary: str | None = None
    soil_organic_carbon_g_kg: float | None = Field(None,ge=0,le=1000)
    soil_nitrogen_g_kg: float | None = Field(None,ge=0,le=1000)
    solar_kwh_m2_day: Nonnegative | None = None
    wind_speed_m_s: Nonnegative | None = None
    root_zone_wetness: float | None = Field(None,ge=0,le=1)
    lag1_yield_t_ha: Nonnegative | None = None

    @model_validator(mode="after")
    def lag(self):
        if (self.mode=="historical") != (self.lag1_yield_t_ha is not None):
            raise ValueError("Supply last year's yield in historical mode only")
        return self

class Water(Input):
    etc_mm: Nonnegative | None = None
    kc: Nonnegative | None = None
    et0_mm: Nonnegative | None = None
    effective_rain_mm: Nonnegative
    usable_storage_mm: Nonnegative
    efficiency_pct: float = Field(gt=0,le=100)
    cost_per_m3: Nonnegative
    available_m3: Nonnegative
    budget_inr: Nonnegative

    @model_validator(mode="after")
    def different_methods(self):
        if self.etc_mm is None:
            if None in (self.kc,self.et0_mm):
                raise ValueError("Supply ETc or both Kc and ET0")
        elif self.kc is not None or self.et0_mm is not None:
            raise ValueError("Use just one ET method")
        return self

class Advice(Selection):
    problems: list[str] = Field(default_factory=list,max_length=15)
    description: str = Field("",max_length=1000)
    area_ha: Area | None = None
    water: Water | None = None
    scenario: Scenario | None = None

    @model_validator(mode="after")
    def check(self):
        if self.water and not self.area_ha:
            raise ValueError("Water screening needs area")
        if self.scenario and any(getattr(self,k)!=getattr(self.scenario,k) for k in ("state","crop","season","area_ha")):
            raise ValueError("Scenario selection must match")
        return self

class Prediction(BaseModel):
    yield_t_ha: float
    production_t: float
    reference_yield_t_ha: float
    reference_production_t: float
    difference_pct: float | None
    warnings: list[str]
    features: dict
    defaulted: list[str]
    model_version: str
    mode: str
    test_mae: float
    limitations: str
