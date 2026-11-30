"""
Geocode the commissary kitchen addresses (run once, then again whenever
you add kitchens to the spreadsheet).

    python prepare_data.py

Uses the free OpenStreetMap Nominatim geocoder (the same approach as the
Boston food access notebook). Nominatim allows one request per second, so the
first run takes about 3-5 minutes. Results are cached in
Data/Processed/kitchen_coordinates.csv, and later runs only look up
addresses that are new.

If an address can't be found, the script tries the address without the
suite/unit number, then falls back to the city + ZIP (marked "approximate").
Anything still missing can be added by hand in Data/Raw/manual_coordinates.csv
with columns: name, latitude, longitude
"""

import sys

import pandas as pd
from geopy.extra.rate_limiter import RateLimiter
from geopy.geocoders import Nominatim

from kitchen_data import COORDS_CSV, RAW_XLSX, clean_kitchens, geocode_queries, load_raw


def main(force: bool = False) -> None:
    kitchens = clean_kitchens(load_raw(RAW_XLSX))
    print(f"Loaded {len(kitchens)} kitchens from {RAW_XLSX.name}")

    COORDS_CSV.parent.mkdir(parents=True, exist_ok=True)
    if COORDS_CSV.exists() and not force:
        cache = pd.read_csv(COORDS_CSV, dtype={"geocode_key": str})
    else:
        cache = pd.DataFrame(
            columns=["geocode_key", "latitude", "longitude", "geocode_level", "geocode_query"]
        )

    done = set(cache.loc[cache["latitude"].notna(), "geocode_key"])
    todo = kitchens.drop_duplicates("geocode_key")
    todo = todo[~todo["geocode_key"].isin(done)]
    print(f"{len(done)} already cached, {len(todo)} to look up\n")

    geolocator = Nominatim(user_agent="commissary_kitchen_map", timeout=10)
    geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1.1, max_retries=2)

    new_rows = []
    for i, row in enumerate(todo.itertuples(), start=1):
        result = None
        for query, level in geocode_queries(row.address, row.state):
            location = geocode(query, country_codes="us")
            if location:
                result = {
                    "geocode_key": row.geocode_key,
                    "latitude": location.latitude,
                    "longitude": location.longitude,
                    "geocode_level": level,
                    "geocode_query": query,
                }
                break
        status = result["geocode_level"] if result else "NOT FOUND"
        print(f"[{i}/{len(todo)}] {row.name[:45]:<45} {status}")
        if result:
            new_rows.append(result)

        # Save progress every 10 lookups so an interruption loses little work.
        if new_rows and (i % 10 == 0 or i == len(todo)):
            cache = pd.concat([cache, pd.DataFrame(new_rows)], ignore_index=True)
            cache = cache.drop_duplicates("geocode_key", keep="last")
            cache.to_csv(COORDS_CSV, index=False)
            new_rows = []

    if new_rows:
        cache = pd.concat([cache, pd.DataFrame(new_rows)], ignore_index=True)
        cache.drop_duplicates("geocode_key", keep="last").to_csv(COORDS_CSV, index=False)

    merged = kitchens.merge(cache, on="geocode_key", how="left")
    missing = merged[merged["latitude"].isna()]
    print("\nGeocoding summary")
    print(merged["geocode_level"].fillna("Not found").value_counts().to_string())
    if len(missing):
        print("\nNot found (add these to Data/Raw/manual_coordinates.csv):")
        for _, r in missing.iterrows():
            print(f"  - {r['name']} | {r['address'] or '(no address)'}")
    print(f"\nSaved: {COORDS_CSV}")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
