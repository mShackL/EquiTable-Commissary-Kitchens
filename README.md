# Commissary Kitchen Map

A two-page Streamlit dashboard for mapping and comparing commissary kitchens.

- **Kitchen Map**: an interactive map of every kitchen. Hover over a pin to see a summary, or click it to see full details (pricing, size, lease terms, features, services, equipment, website). Below the map are a table of all matching kitchens and a CSV download.
- **Insights & Compare**: kitchens by state, starting hourly rates, how common each feature, service, and lease option is, how pricing is published, data coverage, and a side-by-side comparison of up to 3 kitchens.

The sidebar filters apply to both pages: state, search (name, city, or equipment), required features and services, lease options, and maximum hourly rate.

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
- **Duplicates**: rows with the same name and address are merged, keeping the most complete row. The current file has one such duplicate (COM-KIT Commercial Kitchen Spaces), so the app shows 149 kitchens rather than 150.

The original text is always shown in the kitchen detail panel, so you can check the parsed values against it.
