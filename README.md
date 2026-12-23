# Crop-Sathi

A local decision-support prototype for Indian crop yields. Explore reported cultivation, compare two scenarios and review sourced management options. The supplied labels have not been independently matched to official agricultural records. Use this for research and demonstrations.

## Run the prepared workspace

Open PowerShell in this folder. Start Docker Desktop, then run

```powershell
docker compose up -d --build --wait
docker compose ps
```

Open [Crop Explorer](http://localhost:8501) or [FastAPI interactive docs](http://localhost:8000/docs). Create an account and log in. Choose Madhya Pradesh, Kharif and Rice. Continue to the simulator, change rainfall and generate a prediction. Open optimization and select Pests to see a general rule with its source. Use an email or phone number and an 8-128 character password. Ten-digit numbers default to India (+91). Contact verification is optional. See [account and photo setup](docs/Accounts.md).

Run `python -m backend.auth` from the project directory to see the latest 100 registrations and successful logins in UTC. Keep `private/accounts.sqlite` private. Docker mounts the same directory. For API access, POST identifier and password as JSON to /auth/login and use the returned token in the Authorization header as Bearer <token>. Sessions expire after 24 hours or on POST /auth/logout.

For the optional smoke test, set SMOKE_USER and SMOKE_PASSWORD in your shell to a registered test account.

```powershell
Get-Content -Raw tests/smoke.py | docker compose exec -T -e SMOKE_USER -e SMOKE_PASSWORD frontend python -
docker compose logs --tail 60 api frontend
docker compose down
```

The Dockerfile creates one Python image. Compose starts two processes from it. The frontend resolves the API by service name at http://api:8000. The host ports bind to loopback only. Read-only mounts supply models and SQLite. Recreate the API after updating model files because each process caches them. See [deployment notes](docs/Deployment.md).

## Run with Python 3.13

Stop Compose first to free ports. In a new checkout create a virtual environment. An existing workspace with .venv can skip creation.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The repository includes both fitted models, metadata and the SQLite database. A fresh checkout can run the API, frontend and application tests immediately after installing dependencies. Two data verification tests require local training files and skip when those inputs are absent.

**Optional training rebuild.** Only run the following commands if you intend to replace the saved models and reports. Obtain the original combined CSV from its owner, place it at data/raw/crop_yield.csv and check reports/manifest.csv. Git excludes raw data, interim files and processed splits.

```powershell
.\.venv\Scripts\python.exe -m src.preprocessing
.\.venv\Scripts\python.exe -m src.train
.\.venv\Scripts\python.exe -m src.build_dataset
```

Training writes two pipelines, metadata and reports. The snapshot builder generates the area mapping, checksums, high-yield audit, coverage and SQLite lookup. Rebuild the snapshot after editing reference CSVs. Run tests from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
```

In a second PowerShell terminal in this folder run

```powershell
$env:API_BASE_URL="http://127.0.0.1:8000"
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py
```

## Architecture and API

Streamlit sends HTTP requests to FastAPI. Pydantic validates inputs. SQLite supplies the allowed combinations and defaults. A fixed feature list matches each trusted pipeline. Inference clamps negative estimates to zero after inverting the log target. No request trains a model. The rule engine operates independently of the yield estimator.

| Route | Purpose |
|---|---|
| GET /health | Check model loading and SQLite |
| GET /states | State names, including Rajasthan with unavailable coverage |
| GET /crops or /options | Supply state and optionally season |
| GET /conditions or /crop-profile | Supply state, crop and season |
| GET /metadata | Modes, units, categories, validation and test metrics |
| POST /predict | Compare a custom scenario with regional defaults |
| POST /optimize | Retrieve matched rules and optional water screening |

Example request for /predict

```json
{"state":"Madhya Pradesh","crop":"Rice","season":"Kharif","mode":"scenario","area_ha":2,"rainfall_mm":1000,"temperature_c":25,"fertilizer_kg_ha":110,"pesticide_kg_ha":0.3}
```

These are example inputs. Use historical mode only with an actual lag1_yield_t_ha in t/ha. Missing optional features use the combination median or modal soil class through 2018. The response lists defaulted fields. The historical reference keeps the same lag. Farm area only scales production. Crop year indexes the split and lookup window. No calendar year, farm area or monthly weather file enters the model.

## Model card

| Split | Years | Supplied | State-only |
|---|---|---:|---:|
| Train | 2001–2016 | 12,408 | 11,546 |
| Validation | 2017–2018 | 2,026 | 1,865 |
| Test | 2019 | 1,007 | 926 |

The preprocessed target is already log1p(yield). Training uses it once. The feature allowlist excludes production, computed yield, audit fields and the duplicate lag. The models share state, crop, season, primary soil group, seasonal rain, mean temperature, humidity, input rates, pH, soil carbon and nitrogen, radiation, wind and root wetness. Historical mode adds the prior yield. Category and numeric preprocessing fit within each candidate. See [metadata](models/metadata.json) for units, order and ranges. The YAML summarizes the run. Executable settings live in src/train.py and src/feature_engineering.py.

Ridge, Random Forest and two depths each of XGBoost, LightGBM and CatBoost competed on validation MAE in t/ha. The prior-year comparator does not respond to scenario changes. It **beat all historical fitted candidates on validation**. CatBoost was the best fitted historical regressor. Both winners were refitted through 2018 before final testing. Historical tests assume prior outcomes are available each year.

| Model | Validation MAE | 2019 MAE | RMSE | R² | Log MAE | Log RMSE |
|---|---:|---:|---:|---:|---:|---:|
| Previous year | 0.882 | 0.898 | 8.286 | 0.500 | 0.093 | 0.202 |
| Historical CatBoost depth 5 | 1.035 | 0.818 | 4.420 | 0.858 | 0.096 | 0.187 |
| Scenario XGBoost depth 8 | 1.345 | 1.122 | 4.120 | 0.877 | 0.148 | 0.240 |

[Full comparison](reports/model_metrics.csv) · [State and crop errors](reports/group_metrics.csv) · [Historical plot](reports/figures/historical.png) · [Scenario plot](reports/figures/scenario.png). Permutation importance measures changes in log MAE. It does not imply causality. Overall MAE is descriptive and cannot provide an individual prediction interval.

## Data and operating limits

- See [data notes](data/README.md), [coverage](reports/coverage.csv) and [high yields](reports/high_yields.csv). The two original datasets were supplied locally. Their official provenance, original download dates, license and observation flags are unknown. No monthly ingestion or external weather calls are used.
- The state-only benchmark retains supplied aggregate crop labels. The UI excludes aggregate labels and requires a record in 2014–2018. This gives 951 combinations, 48 crop labels and 27 states. Rajasthan has no rows. Shares divide summed area by total listed individual crop area within the same state and season over that window. Coverage can be partial. Cross-season shares are incomparable. Historical medians are descriptive.
- The source labels require audit, especially bales and large outliers such as Andhra Pradesh onion in 2017. Historical Ridge extrapolated badly on the inverse scale. Zero yields were retained. There are 57 zero records including four coconut rows. Coconut and sparse 2020 are excluded from modeling.
- Weather represents one city per state and soil values are proxies. Fertilizer and pesticide rates can encode year rather than farm practice. Seasonal weather inputs are hypothetical or realized conditions. No pre-season forecast skill, crop switching gain or chemical dose is established.
- The supplied partial release supplements the earlier Rice, Wheat, Maize and Soyabean profiles. State calendars and zonal advisories have distinct scopes. Each row links to its source. See [FAO crop water needs](https://www.fao.org/4/S2022E/s2022e02.htm), [Indian crop calendars, Appendix V](https://nccd.gov.in/uploads/Agricultural_Statisitcs_at_a_Glance_2024_25_11da3cd37d.pdf) and [ICAR Kharif guidance](https://icar.org.in/sites/default/files/2025-10/ICAR-En-Kharif-Agro-Advisories-for-Farmers-2025.pdf). The review date records source collection only. Local expert approval is pending.
- Optimization matches labels and text keywords. Check stage and geographic applicability. Unmatched problems return unavailable. The optional water screen subtracts effective rainfall and usable storage from ETc, floors at zero and divides by fractional efficiency. Each mm over one hectare equals 10 m³. The API also accepts Kc and ET0 for one period. Use local values. There is no automatic dosing, irrigation scheduling or profit ranking without verified response and cost data.
- The two original planning PDFs stay local and are excluded from Git. All rights reserved. See [LICENSE](LICENSE). Confirm rights for data, models and reports before making the repository public.


## Agricultural reference release v0.1

Crop Explorer retrieves /conditions using all three exact labels. The original response fields remain available. The additional guidance object contains display entries with values, source links and scope. A general reference does not establish a local optimum. Missing entries display Data Not Available. No advisory value becomes an input to either model or a water or budget limit.

The supplied CSV is stored in data/reference/crop_sathi_reference.csv. To refresh only this table in an existing database run the following from the repository root.

```powershell
python -m src.import_guidance
python -m pytest -q tests
```

Optionally append `--check-sqlite PATH` to the import command to compare the matching SQLite release read-only. The importer checks the schema, exact key set and duplicates before updating crop_guidance in a single transaction. Repeating the import with unchanged data leaves the table unchanged. Keep the original State, Crop and Season spelling. The normal snapshot builder runs this migration as well.

[Coverage by combination](reports/guidance_coverage.csv) records which sources the UI can show. Of 951 supplied records, 418 await research, 528 have general information only and five have partial regional calendars. All require local validation. The [ICAR advisory](https://icar-nsri.res.in/pdfdoc/Advisory2026/June%288-14%29%2C%202026.pdf) gives zonal sowing windows. Confirm applicability with a [local KVK](https://icar.org.in/sites/default/files/Circulars/ICAR-Telephone-Directory-2026.pdf#page=162) or [state department](https://www.india.gov.in/category/agriculture-rural-environment/subcategory/research-marketing/details/departments-of-agriculture-of-states-and-union-territories).

Water use covers a growing period. Surface examples are separate totals. Growing-phase rainfall is separate from annual rainfall. The supplied file has no harvest windows, annual rainfall or dedicated irrigation schedule. Some fields have other sources in the existing database. Irrigation stages describe conditional moisture checks only. The legacy NATMO rice PDF was indexed but failed local certificate validation during review. Keep certificate verification enabled.
