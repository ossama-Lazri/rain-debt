# Rain Debt

[![CI](https://github.com/ossama-Lazri/rain-debt/actions/workflows/ci.yml/badge.svg)](https://github.com/ossama-Lazri/rain-debt/actions/workflows/ci.yml)

Morocco [declared its seven-year drought over in January 2026](https://cyprus-mail.com/2026/01/12/morocco-declares-end-of-seven-year-drought-after-winter-rains).
How much rainfall deficit built up in 12 farming areas since September 2018, how much
did 2025/26 repay, and how long could full repayment take?

## Answer

From September 2018 to August 2025, a rainfall deficit built up in all 12 areas, from
105 mm in Tafilalet to 1,114 mm in Loukkos. The 2025/26 season was wetter than normal in
11 of 12 areas and repaid a median of 26% of the debt, but all 12 areas still owe rain.
If future years resemble the past, 10 of 12 areas have still not repaid after 30 years
in more than half of the simulations, which are scenarios and not forecasts.

**[See the full results on the web page](https://ossama-lazri.github.io/rain-debt/)**

![Rain balance of the 12 areas since September 2018. All 12 are still in debt.](docs/figures/debt_ledger.png)

## Key results

| Area | Normal rain (mm a year) | Debt before 2025/26 (mm) | Months of normal rain | 2025/26 vs normal (mm) | Repaid | Still owed (mm) | Repaid within 30 years |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Loukkos | 751 | 1,114 | 17.8 | 330 | 30% | 785 | 37% |
| Gharb | 455 | 506 | 13.3 | 201 | 40% | 305 | 52% |
| Zaer | 451 | 566 | 15.1 | 132 | 23% | 434 | 44% |
| Saiss | 480 | 512 | 12.8 | 140 | 27% | 372 | 48% |
| Chaouia | 319 | 509 | 19.2 | 126 | 25% | 383 | 44% |
| Doukkala | 258 | 581 | 27.1 | 166 | 29% | 415 | 28% |
| Abda | 252 | 663 | 31.5 | 146 | 22% | 517 | 26% |
| Tadla | 537 | 741 | 16.6 | 257 | 35% | 484 | 36% |
| Haouz | 270 | 425 | 18.9 | 167 | 39% | 258 | 46% |
| Souss | 254 | 650 | 30.8 | 65 | 10% | 585 | 20% |
| Moulouya | 348 | 711 | 24.5 | −46 | −6% | 757 | <1% |
| Tafilalet | 116 | 105 | 10.9 | 24 | 23% | 81 | 71% |

Normal is the mean annual rain of 1990/91 to 2019/20. A negative share means that the
debt grew. The last column is the share of simulations that repay within 30 years.

The number of areas that repay within 30 years in at least half of the simulations
depends on the assumptions: 2 of 12 in the main scenario, 3 when only the most recent
20 years are drawn, and 0 with a 1982 to 2011 baseline. All 12 areas are still in debt
in every case, and also when the balance starts in any hydrological year from 2015 to
2020. The amount does depend on the start: the 2026 balance of Loukkos varies most, from
−1,121 to −598 mm ([details](docs/METHOD.md#8-robustness)).

## How it works

| Command | What it does |
| --- | --- |
| `fetch` | Downloads daily rain (ERA5) and temperature (NASA POWER) for one point per area |
| `clean` | Checks the data and builds daily and monthly tables |
| `analyse` | Computes the rain debt, drought indices, trends and repayment scenarios |
| `report` | Draws the figures and builds the web page |
| `all` | Runs `clean`, `analyse` and `report` |

Rain debt is the running total of annual rain minus normal rain since September 2018,
when that total is negative. Formulas, assumptions and references are in
[docs/METHOD.md](docs/METHOD.md). Every column is described in
[docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md).

## Run it

Requires Python 3.12 or later.

```bash
git clone https://github.com/ossama-Lazri/rain-debt.git
cd rain-debt
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"

python -m raindebt fetch   # about 4 minutes, needs internet
python -m raindebt all
pytest
```

The processed tables are in the repository, so `analyse`, `report` and `pytest` also work
without `fetch`.

## Project structure

```text
src/raindebt/
  config.py      paths, dates, baseline and areas
  fetch.py       downloads
  clean.py       checks, cleaning and monthly totals
  climate.py     rain array and evapotranspiration
  debt.py        rain debt and drought indices
  stats.py       trends, repayment scenarios and robustness
  charts.py      figures
  report.py      page text and assembly
  page.py        page charts and tables
  web/           page template, style and script
tests/           tests on synthetic data, and checks of this documentation
data/processed/  result tables
docs/            web page, font, figures, method and data dictionary
```

## Limits

- ERA5 and NASA POWER are gridded estimates, not rain gauges. The results have not been
  checked against Moroccan station records.
- NASA POWER rainfall was rejected because of false storms in 2020 to 2025
  ([details](docs/METHOD.md#1-rainfall-source)).
- One point represents each area.
- Mountain snow is poorly captured.
- Rain debt does not measure dams, rivers or groundwater.
- Simulations are not forecasts. They assume independent years and a future that
  resembles the past.

## Data credit

**Rainfall:** [Weather data by Open-Meteo.com](https://open-meteo.com/), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The source is the ERA5
reanalysis (Hersbach et al., 2020, <https://doi.org/10.1002/qj.3803>). Daily values were
summed and analysed by this project.

**Temperature:** The data was obtained from the National Aeronautics and Space
Administration (NASA) Langley Research Center (LaRC) Prediction of Worldwide Energy
Resource (POWER) Project funded through the NASA Earth Science/Applied Science Program.
[POWER](https://power.larc.nasa.gov/) Daily API v2.10.6.

Both sources were downloaded on 26 December 2026.

## Licence

The code is under the [MIT licence](LICENSE). The Archivo typeface is under the
[SIL Open Font License 1.1](docs/fonts/OFL.txt). The weather data keeps the terms of its
providers.
