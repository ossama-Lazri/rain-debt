# Rain Debt

Morocco declared its seven-year drought over in January 2026. How much rainfall
deficit built up in 12 farming areas since September 2018, how much did 2025/26
repay, and how long could full repayment take?

Status: in development. Results: [docs/index.html](docs/index.html).

![Rain balance of the 12 areas since September 2018](docs/figures/debt_ledger.png)

## Definitions

- A hydrological year runs from 1 September to 31 August and is named by its end
  year: 2025/26 is 2026.
- Study period: 1 September 1981 to 31 August 2026 (45 hydrological years).
- Baseline: hydrological years 1991 to 2020.
- Each farming area is represented by a single point.

## Data

| Variable | Source |
| --- | --- |
| Rainfall used for all results | ERA5 reanalysis, through [Open-Meteo](https://open-meteo.com/) |
| Temperature | [NASA POWER](https://power.larc.nasa.gov/) daily API |
| Rainfall kept for comparison | NASA POWER, PRECTOTCORR |

Raw responses are saved in `data/raw`, which is not committed.

### Why not NASA POWER rainfall

NASA POWER was the first choice for rainfall. Checks showed days that cannot be real,
such as 550 mm in Tafilalet on 20 September 2021, when ERA5 has no rain. A storm of
50 mm or more is called unsupported when ERA5 has less than 20% of its rain over the
three days centred on it.

| Hydrological years | NASA POWER storms | Unsupported |
| --- | --- | --- |
| 1982 to 2019 | 70 | 5 |
| 2020 to 2025 | 33 | 25 |
| 2026 | 1 | 0 |

The errors are concentrated in the drought years and would hide part of the deficit.
ERA5 replaces NASA POWER for the whole period, because changing source partway through
would create an artificial break. The 2020 and 2026 limits were chosen after seeing
the errors, so the table describes the problem and is not an independent test.

### Limits

ERA5 is a weather model constrained by observations, not a set of rain gauges. Each
value describes a grid cell of about 25 km, so local rainfall can differ. The results
have not been checked against Moroccan station records.

ET0 looks low for Abda and Loukkos (about 850 and 950 mm a year, against 1,235 mm or
more elsewhere). Both are near the coast, where a coarse NASA POWER cell may include
sea and narrow the daily temperature range. This does not affect the rain debt.

### Cleaning rules

- Missing rain is never filled. Negative rain is reported and treated as missing.
- Daily rain above 200 mm is reported for review and left unchanged.
- Temperature gaps of up to 3 days are interpolated within each area.
- A month with fewer than 90% valid rain days has no rain total.

Files in `data/processed`:

| File | Content |
| --- | --- |
| `daily.csv.gz` | One row per area and day |
| `monthly.csv` | One row per area, hydrological year and month |
| `quality_report.csv` | Problems found, per area |
| `rain_source_comparison.csv` | NASA POWER against ERA5, per area and period |
| `annual.csv` | Rain, evapotranspiration, anomalies, balance and indices per year |
| `debt.csv` | Rain debt and repayment per area |
| `trends.csv` | Trend tests for annual rain and ET0 |
| `repayment.csv` | Main repayment scenario |
| `robustness.csv` | Main and alternative scenarios |

In these files `rain_mm` is ERA5 and `rain_power_mm` is NASA POWER.

`balance_mm` in `annual.csv` is empty before 2019, where the debt calculation starts.

## Method

- Normal rain is the mean annual rain of the baseline years.
- Anomaly: annual rain minus normal rain.
- Balance: running total of the anomalies from 2019, starting at 0. Rain debt is a
  negative balance.
- Repaid share: 2026 anomaly divided by the debt at the end of 2025. It is negative if
  2026 was drier than normal, above 1 if 2026 brought more than the debt, and empty if
  there was no debt.
- 1 mm of rain is 10 m3 per hectare.
- Reference evapotranspiration (ET0) uses the Hargreaves-Samani equation from FAO-56.
- Drought indices rank the 45 years of each area, for rain and for rain minus ET0, and
  convert the ranks to a normal scale centred on 0.
- Trends from 1982 to 2026 use the Mann-Kendall test and the Theil-Sen slope, with
  Benjamini-Hochberg adjusted p-values across the 12 areas.
- Repayment scenarios add randomly drawn past years to the 2026 balance, 10,000 times
  over 30 years. All areas use the same drawn year. Repaid means that the balance
  reached 0 at least once.

The scenarios treat years as independent and assume that the past represents the
future. They are not forecasts.

Rain debt describes rainfall only, not dam or groundwater levels.

## Setup

Requires Python 3.12 or later.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

## Usage

```bash
python -m raindebt info
python -m raindebt fetch --test   # print 10 days per source, save nothing
python -m raindebt fetch          # download all areas, skip existing files
python -m raindebt fetch --force  # download everything again
python -m raindebt clean          # build the tables in data/processed
python -m raindebt analyse        # compute debt, trends and repayment scenarios
python -m raindebt report         # draw the figures and build docs/index.html
pytest
```

## Licence

MIT. See [LICENSE](LICENSE).
