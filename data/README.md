# Crop-Sathi data

Raw inputs are copies of crop_yield_combined.csv and monthly weather.csv. Keep raw files unchanged. Use interim for intermediate tables and processed for model inputs. Reference CSVs feed the SQLite snapshot. See ../README.md for provenance and scope.

## Yield preprocessing

Run `python src/preprocessing.py` from Crop-Sathi with Python 3. Verify with `python -m unittest discover -s tests`.

- interim/coconut.csv keeps all original columns. Coconut yields use nuts per hectare despite the original header.
- interim/zero_yield_review.csv copies zero rows across all crops for inspection. These rows remain in their respective datasets. Two 2017 Tamil Nadu cotton records have positive production. Zero production alone cannot confirm crop failure.
- processed contains train (2001-2016), validation (2017-2018), test (2019) and bonus_2020 (2020). All exclude coconut.
- Separate log1p_yield_t_ha from the features before fitting. Apply math.expm1 to predictions to recover t/ha. Fertilizer and pesticide rates are kg/ha.
- Use lag1_yield_t_ha only for forecasts where the prior year's actual yield is available. Drop it for the comparison without prior yield.
