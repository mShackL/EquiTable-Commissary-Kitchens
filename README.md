# Commissary Kitchen Map

A three-page Streamlit dashboard for mapping and comparing commissary kitchens.

- **Kitchen Map**: an interactive map of every kitchen. Hover over a pin to see a summary, or click it to see full details (pricing, size, lease terms, features, services, equipment, website). Below the map are a table of all matching kitchens and a CSV download.
- **Insights & Compare**: kitchens by state, starting hourly rates, how common each feature, service, and lease option is, how pricing is published, data coverage, and a side-by-side comparison of up to 3 kitchens.
- **Regions & Cost**: Boston (the baseline) against New York City, Houston, Chicago, and the San Francisco Bay Area. Pick a region to see its map, headline numbers, and kitchen cost table. Below that are a five-region comparison table and a "Cost & Standard of Living" section with commercial rent ranges (midpoint marked), cost of living, and listed vs. adjusted hourly rates. All sources are in a collapsed "Sources & notes" section at the bottom of the page.

The sidebar filters apply to all pages: state, search (name, city, or equipment), required features and services, lease options, and maximum hourly rate. The commercial rent and cost-of-living charts are area figures, so the filters don't change them.

## Focus regions

| Region | Rule |
|---|---|
| Boston (baseline) | within 50 miles of downtown Boston (includes some NH and RI kitchens) |
| Northeast: New York City | within 50 miles of downtown Manhattan |
| South: Houston | within 50 miles of downtown Houston |
| Midwest: Chicago | within 50 miles of downtown Chicago |
| West: SF Bay Area | within 50 miles of downtown San Francisco (includes San Jose and Napa, not Sacramento) |

Everything else is "Other". To change the radius, edit `FOCUS_RADIUS_MILES` in `kitchen_data.py`. Kitchens without coordinates are matched by state and city name. Medians and percentages based on fewer than 3 kitchens are hidden.

## Updating area_costs.csv

`Data/Raw/area_costs.csv` has one row per area. Keep the `area` names as they are.

| Column | Contents |
|---|---|
| `cost_of_living_index` | BEA Regional Price Parity, all items (US = 100), for the metro area |
| `rent_low_per_sqft_year`, `rent_high_per_sqft_year` | low and high end of the rent range, in dollars per sq ft per **year** |
| `rent_type` | the kind of space and lease basis behind the rent |
| `source`, `source_url`, `as_of_date` | two entries each, separated by a vertical bar: cost of living first, then rent |

Add a source and date for every number you enter. If there is no figure, leave the number blank and write `TODO`; the chart shows "No figure yet". Never fill in an estimate. After saving, press **C** in the app to clear the cache.

Where the current figures come from:

- Cost of living: [BEA Regional Price Parities](https://www.bea.gov/data/prices-inflation/regional-price-parities-state-and-metro-area), also on FRED. The values are for 2024. BEA's next annual release (2025 data) is scheduled for December 10, 2026.
- Houston rent: low end from the Cushman & Wakefield Houston Retail MarketBeat, Q2 2026; high end from a Weitzman report via Bisnow, Class A small-shop space inside the 610 Loop ($50-70 per sq ft, date unverified). Links still TODO.
- Other rent: ranges provided by the project team. **Still TODO:** the original source, link and date for those, and the type of space (`rent_type`) for every region. Fill these in before relying on comparisons between regions.

| Area | Rent range ($ per sq ft per year) | Midpoint of range |
|---|---|---|
| Boston | 25 to 46 | 35.50 |
| New York City | 150 to 400 | 275 |
| Houston | 21.52 to 70 | 45.76 |
| Chicago | 15 to 85 | 50 |
| SF Bay Area | 18 to 95.40 | 56.70 |

## How the cost measures are calculated

- **Cost-of-living-adjusted hourly rate** = starting hourly rate ÷ (cost of living index ÷ 100). It expresses a local price in "national average" dollars. For example, with an index of 110, a $33/hour kitchen is $33 ÷ 1.10 = $30/hour. Kitchens in "Other" have no adjusted rate.
- **Midpoint of range** = (rent low + rent high) ÷ 2. It is used wherever a single rent number is needed (`rent_mid_per_sqft_year`). It is not an average of actual rents.
- **Rough monthly cost per sq ft** = starting monthly rate ÷ smallest listed sq ft, only when both exist. It is rough because many listings give the size of the whole facility, not the rented space. It is per month, while the commercial rent ranges are per year, and the two should not be compared directly.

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
- **Duplicates**: rows with the same name and address are merged, keeping the most complete row. The current file has one such duplicate, so 202 rows become 201 kitchens.

The original text is always shown in the kitchen detail panel, so you can check the parsed values against it.
