# Commissary Kitchen Map

A three-page Streamlit dashboard for mapping and comparing commissary kitchens.

- **Kitchen Map**: an interactive map of every kitchen. Hover over a pin to see a summary, or click it to see full details (pricing, size, lease terms, features, services, equipment, website). Below the map are a table of all matching kitchens and a CSV download.
- **Insights & Compare**: kitchens by state, starting hourly rates, how common each feature, service, and lease option is, how pricing is published, data coverage, and a side-by-side comparison of up to 3 kitchens.
- **Regions & Cost**: Boston (the baseline) against New York City, Texas, Chicago, and the San Francisco Bay Area. Pick a region to see its map, headline numbers, and kitchen cost table. Below that are a five-region comparison table and a "Cost & Standard of Living" section with commercial rent, cost of living, and listed vs. adjusted hourly rates.

The sidebar filters apply to all pages: state, search (name, city, or equipment), required features and services, lease options, and maximum hourly rate. The commercial rent and cost-of-living charts are area figures, so the filters don't change them.

## Focus regions

| Region | Rule |
|---|---|
| Boston (baseline) | within 50 miles of downtown Boston (includes some NH and RI kitchens) |
| Northeast: New York City | within 50 miles of downtown Manhattan |
| South: Texas | state is Texas (no kitchens in the data yet) |
| Midwest: Chicago | within 50 miles of downtown Chicago |
| West: SF Bay Area | within 50 miles of downtown San Francisco (includes San Jose and Napa, not Sacramento) |

Everything else is "Other". To change the radius, edit `FOCUS_RADIUS_MILES` in `kitchen_data.py`. Kitchens without coordinates are matched by state and city name. Medians and percentages based on fewer than 3 kitchens are hidden.

## Updating area_costs.csv

`Data/Raw/area_costs.csv` has one row per area. Keep the `area` names as they are.

| Column | Contents |
|---|---|
| `cost_of_living_index` | BEA Regional Price Parity, all items (US = 100), for the metro area, or the state for Texas |
| `commercial_rent_per_sqft_year` | average asking rent in dollars per sq ft per **year** |
| `rent_type` | the kind of space and lease basis behind the rent |
| `source`, `source_url`, `as_of_date` | two entries each, separated by a vertical bar: cost of living first, then rent |

Add a source and date for every number you enter. If there is no published figure, leave the number blank and write `TODO`; the charts show "No figure yet". Never fill in an estimate. After saving, press **C** in the app to clear the cache.

Where to look:

- Cost of living: [BEA Regional Price Parities](https://www.bea.gov/data/prices-inflation/regional-price-parities-state-and-metro-area), also on FRED. The current values are for 2024. BEA's next annual release (2025 data) is scheduled for December 10, 2026.
- Rent: [Cushman & Wakefield U.S. Industrial MarketBeat](https://assets.cushmanwakefield.com/-/media/cw/marketbeat-pdfs/2026/q3/us-reports/national/q32026usindustrialmarketbeat.pdf), published quarterly. The current values are Q3 2026 (preliminary).

Judgment calls in the current rent figures (all industrial, NNN, which excludes taxes, insurance, and maintenance):

- **New York City** uses the "NY Outer Boroughs" market ($27.31). It does not cover Manhattan, Long Island, or New Jersey.
- **SF Bay Area** has no single published figure. The file uses "Oakland/East Bay" ($14.80), the largest submarket. Others: San Francisco North Bay $14.03, San Jose $20.66, San Francisco Peninsula $25.68.
- **Texas** is TODO because the report has no statewide figure. Its Texas markets are Austin $11.96, Dallas/Ft. Worth $9.76, San Antonio $8.85, El Paso $8.25, Houston $8.16.

## How the cost measures are calculated

- **Cost-of-living-adjusted hourly rate** = starting hourly rate ÷ (cost of living index ÷ 100). It expresses a local price in "national average" dollars. For example, with an index of 110, a $33/hour kitchen is $33 ÷ 1.10 = $30/hour. Kitchens in "Other" have no adjusted rate.
- **Rough monthly cost per sq ft** = starting monthly rate ÷ smallest listed sq ft, only when both exist. It is rough because many listings give the size of the whole facility, not the rented space. It is per month, while the commercial rent chart is per year, and the two should not be compared directly.

## Folder layout

```
commissary_kitchen_map/
├── app.py                  # Streamlit dashboard
├── kitchen_data.py         # cleaning + parsing of the spreadsheet
├── prepare_data.py         # geocodes addresses (run once)
├── requirements.txt
├── .streamlit/config.toml  # theme
└── Data/
    ├── Raw/
    │   ├── Commissary_Kitchen_2.xlsx
    │   ├── area_costs.csv           # cost of living + commercial rent by area
    │   └── manual_coordinates.csv   # optional hand-entered pins
    └── Processed/
        └── kitchen_coordinates.csv  # created by prepare_data.py
```

## Setup (VS Code terminal)

```bash
cd commissary_kitchen_map
python -m venv .venv
# Windows:      .venv\Scripts\activate
# Mac/Linux:    source .venv/bin/activate
pip install -r requirements.txt

python prepare_data.py      # geocode addresses (about 3-5 minutes the first time)
streamlit run app.py
```

## Updating the data

1. Replace or edit `Data/Raw/Commissary_Kitchen_2.xlsx`, keeping the same column headers.
2. Run `python prepare_data.py` again. It only looks up addresses that are new.
3. Refresh the app. If it still shows the old data, press **C** in the app to clear the cache.

If an address can't be found, the script prints it. To place it on the map, add a row to `Data/Raw/manual_coordinates.csv` with columns `name,latitude,longitude`. To get coordinates, right-click the spot in Google Maps.

## How the free-text fields are interpreted

- **Starting hourly rate**: the lowest `$X/hour` (or `/hr`, `per hour`) amount in *Pricing Rate*. For example, "$20-$30/hour" becomes $20.
- **Starting monthly rate**: the lowest `$X/month` amount in *Pricing Rate*. Amounts under $150 are skipped because they are usually membership or storage fees.
- **Features / Services / Lease options**: keyword matches in the *Features*, *Additional Services*, and *Lease / Lease Details* columns. A kitchen only counts as having a feature if its listing mentions it.
- **Duplicates**: rows with the same name and address are merged, keeping the most complete row. The current file has one such duplicate, so 166 rows become 165 kitchens.

The original text is always shown in the kitchen detail panel, so you can check the parsed values against it.
