# Rain Debt

Morocco declared its seven-year drought over in January 2026. How much rainfall
deficit built up in 12 farming areas since September 2018, how much did 2025/26
repay, and how long could full repayment take?

Status: in development. No results yet.

## Definitions

- A hydrological year runs from 1 September to 31 August and is named by its end
  year: 2025/26 is 2026.
- Study period: 1 September 1981 to 31 August 2026 (45 hydrological years).
- Baseline: hydrological years 1991 to 2020.
- Each farming area is represented by a single point.

## Data

Daily rainfall (PRECTOTCORR) and temperature (T2M, T2M_MAX, T2M_MIN) come from the
[NASA POWER](https://power.larc.nasa.gov/) daily API. Raw responses are saved in
`data/raw`, which is not committed.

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
python -m raindebt fetch --test   # print 10 days for one area, save nothing
python -m raindebt fetch          # download all areas, skip existing files
python -m raindebt fetch --force  # download everything again
pytest
```

## Licence

MIT. See [LICENSE](LICENSE).
