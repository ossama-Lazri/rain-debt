# Data dictionary

All files are in `data/processed`. An empty cell means that there is no value.

- `area` is the name of the farming area. Coordinates are in `src/raindebt/config.py`.
- `hydro_year` is the end year of the hydrological year: 2025/26 is 2026.
- `hydro_month` runs from 1 (September) to 12 (August).
- Shares and probabilities are fractions: 0.30 means 30%.
- Rain is ERA5 unless the column name contains `power`. Temperature is NASA POWER.

## daily.csv.gz

One row per area and day: 12 areas × 16,436 days.

| Column | Unit | Meaning |
| --- | --- | --- |
| `area` | text | Farming area |
| `date` | YYYY-MM-DD | Day |
| `rain_mm` | mm per day | ERA5 rain, used for all results |
| `rain_power_mm` | mm per day | NASA POWER rain, for comparison only |
| `t_mean` | °C | Mean temperature at 2 m |
| `t_max` | °C | Maximum temperature at 2 m |
| `t_min` | °C | Minimum temperature at 2 m |
| `hydro_year` | year | Hydrological year |
| `hydro_month` | 1 to 12 | Hydrological month |

## monthly.csv

One row per area, hydrological year and month: 12 × 45 × 12 = 6,480 rows.

| Column | Unit | Meaning |
| --- | --- | --- |
| `area` | text | Farming area |
| `hydro_year` | year | Hydrological year |
| `hydro_month` | 1 to 12 | Hydrological month |
| `rain_mm` | mm per month | ERA5 rain; empty if fewer than 90% of days are valid |
| `t_mean` | °C | Mean of the daily mean temperatures |
| `t_max` | °C | Mean of the daily maximum temperatures |
| `t_min` | °C | Mean of the daily minimum temperatures |
| `valid_rain_days` | days | Days with an ERA5 rain value |
| `days_in_month` | days | Length of the month |
| `rain_power_mm` | mm per month | NASA POWER rain, same 90% rule, for comparison only |

## quality_report.csv

One row per area. Every value is a count; 0 means that no problem was found.

| Column | Unit | Meaning |
| --- | --- | --- |
| `area` | text | Farming area |
| `duplicate_dates_era5` | days | Repeated dates in the ERA5 file |
| `outside_period_era5` | days | ERA5 dates outside the study period |
| `missing_days_era5` | days | Dates with no ERA5 row |
| `duplicate_dates_power` | days | Repeated dates in the NASA POWER file |
| `outside_period_power` | days | NASA POWER dates outside the study period |
| `missing_days_power` | days | Dates with no NASA POWER row |
| `missing_rain` | days | Days without an ERA5 rain value |
| `missing_power_rain` | days | Days without a NASA POWER rain value |
| `missing_temperature` | days | Days without at least one of the three temperatures |
| `negative_rain` | days | Days with negative rain in either source |
| `extreme_rain` | days | Days with more than 200 mm of ERA5 rain |
| `t_min_above_t_max` | days | Days whose minimum temperature exceeds the maximum |
| `power_unsupported_storms` | days | NASA POWER days of 50 mm or more not supported by ERA5 |
| `temperatures_filled` | values | Temperature values filled by interpolation |
| `incomplete_months` | months | Months without an ERA5 rain total |

## rain_source_comparison.csv

One row per area and period: 12 × 3 rows.

| Column | Unit | Meaning |
| --- | --- | --- |
| `area` | text | Farming area |
| `period` | text | Hydrological years compared |
| `power_storms` | days | NASA POWER days of 50 mm or more |
| `unsupported_storms` | days | Those for which ERA5 has less than 20% of the rain over three days |
| `monthly_correlation` | −1 to 1 | Correlation between the monthly totals of the two sources |

## annual.csv

One row per area and hydrological year: 12 × 45 = 540 rows.

| Column | Unit | Meaning |
| --- | --- | --- |
| `area` | text | Farming area |
| `hydro_year` | year | Hydrological year |
| `rain_mm` | mm per year | ERA5 rain |
| `et0_mm` | mm per year | Reference evapotranspiration (water demand) |
| `rain_minus_et0_mm` | mm per year | Rain minus ET0 |
| `anomaly_mm` | mm per year | Rain minus the 1991 to 2020 mean |
| `anomaly_percent` | % | Anomaly divided by the 1991 to 2020 mean |
| `balance_mm` | mm | Running total of anomalies since 2019; negative means debt; empty before 2019 |
| `rain_index` | no unit | Drought index of rain; 0 is the median year, negative is dry |
| `rain_minus_et0_index` | no unit | Drought index of rain minus ET0 |

## debt.csv

One row per area.

| Column | Unit | Meaning |
| --- | --- | --- |
| `area` | text | Farming area |
| `normal_rain_mm` | mm per year | Mean annual rain, 1991 to 2020 |
| `debt_2025_mm` | mm | Rain debt at the end of 2025, before the wet year |
| `debt_2025_months_of_normal_rain` | months | The same debt in months of normal rain |
| `debt_2025_m3_per_ha` | m³ per hectare | The same debt as a volume |
| `anomaly_2026_mm` | mm | Rain of 2026 minus normal |
| `repaid_share` | fraction | 2026 anomaly divided by the debt; negative if the debt grew; empty without debt |
| `remaining_debt_2026_mm` | mm | Rain debt at the end of 2026 |

## start_year.csv

One row per area and start year: 12 × 6 = 72 rows. The rows with `start_year` 2019 are
the main result.

| Column | Unit | Meaning |
| --- | --- | --- |
| `area` | text | Farming area |
| `start_year` | year | First hydrological year counted, 2015 to 2020 |
| `balance_2026_mm` | mm | Sum of the anomalies from `start_year` to 2026; negative means debt |

## trends.csv

One row per variable and area: 2 × 12 rows, for 1982 to 2026.

| Column | Unit | Meaning |
| --- | --- | --- |
| `variable` | text | `rain` or `ET0` |
| `area` | text | Farming area |
| `slope_mm_per_decade` | mm per decade | Theil-Sen slope |
| `s` | no unit | Mann-Kendall statistic |
| `p_value` | 0 to 1 | Two-sided p-value |
| `p_adjusted` | 0 to 1 | Benjamini-Hochberg p-value across the 12 areas |
| `conclusion` | text | `increasing`, `decreasing` or `no clear evidence of a trend` (limit 0.05) |

## repayment.csv

One row per area, for the main scenario.

| Column | Unit | Meaning |
| --- | --- | --- |
| `area` | text | Farming area |
| `scenario` | text | `main` |
| `balance_2026_mm` | mm | Starting balance; negative means debt |
| `mean_sampled_anomaly_mm` | mm per year | Mean anomaly of the years that can be drawn |
| `repaid_within_5_years` | fraction | Share of simulations that reach 0 within 5 years |
| `repaid_within_10_years` | fraction | The same within 10 years |
| `repaid_within_20_years` | fraction | The same within 20 years |
| `repaid_within_30_years` | fraction | The same within 30 years |
| `median_years` | years or text | Year by which half of the simulations have repaid, or `more than 30` |

## robustness.csv

One row per area and scenario: 12 × 3 rows. The columns are those of `repayment.csv`.
`scenario` is `main`, `recent 20 years sampled` or `baseline 1982-2011`.

| Column | Unit | Meaning |
| --- | --- | --- |
| `area` | text | Farming area |
| `scenario` | text | Scenario name |
| `balance_2026_mm` | mm | Starting balance with the baseline of the scenario |
| `mean_sampled_anomaly_mm` | mm per year | Mean anomaly of the years that can be drawn |
| `repaid_within_5_years` | fraction | Share of simulations that reach 0 within 5 years |
| `repaid_within_10_years` | fraction | The same within 10 years |
| `repaid_within_20_years` | fraction | The same within 20 years |
| `repaid_within_30_years` | fraction | The same within 30 years |
| `median_years` | years or text | Year by which half of the simulations have repaid, or `more than 30` |
