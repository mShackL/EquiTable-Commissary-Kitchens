"""
Data loading and cleaning for the Commissary Kitchen Map.

The raw spreadsheet stores most details (pricing, features, lease terms) as
free text. This module turns that text into fields the dashboard can filter
and chart, while always keeping the original text for display.
"""

from pathlib import Path
import re

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parent
RAW_XLSX = PROJECT_DIR / "Data" / "Raw" / "Commissary_Kitchen_2.xlsx"
COORDS_CSV = PROJECT_DIR / "Data" / "Processed" / "kitchen_coordinates.csv"
MANUAL_COORDS_CSV = PROJECT_DIR / "Data" / "Raw" / "manual_coordinates.csv"
AREA_COSTS_CSV = PROJECT_DIR / "Data" / "Raw" / "area_costs.csv"

# ---------------------------------------------------------------------------
# Focus regions (Boston is the baseline the others are compared against)
# ---------------------------------------------------------------------------
FOCUS_RADIUS_MILES = 50  # applies to every metro area below

METRO_CENTERS = {  # downtown (latitude, longitude)
    "Boston": (42.3601, -71.0589),
    "New York City": (40.7128, -74.0060),
    "Houston": (29.7604, -95.3698),
    "Chicago": (41.8781, -87.6298),
    "SF Bay Area": (37.7749, -122.4194),
}

# Only used for kitchens without coordinates: (state, city names in the address).
FALLBACK_CITIES = {
    "Boston": ("Massachusetts", [
        "Boston", "Cambridge", "Somerville", "Brookline", "Quincy", "Newton",
    ]),
    "New York City": ("New York", [
        "New York", "Brooklyn", "Bronx", "Queens", "Staten Island", "Long Island City",
    ]),
    "Houston": ("Texas", ["Houston"]),
    "Chicago": ("Illinois", ["Chicago", "Evanston", "Oak Park"]),
    "SF Bay Area": ("California", [
        "San Francisco", "Oakland", "Berkeley", "Emeryville", "San Jose",
        "Hayward", "Richmond",
    ]),
}

# Display order and page labels.
FOCUS_AREAS = {
    "Boston": "Boston (baseline)",
    "New York City": "Northeast: New York City",
    "Houston": "South: Houston",
    "Chicago": "Midwest: Chicago",
    "SF Bay Area": "West: SF Bay Area",
}

# Medians and percentages are hidden when fewer kitchens than this have a value.
MIN_KITCHENS_FOR_STAT = 3

STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR",
    "California": "CA", "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE",
    "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI",
    "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS",
    "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
    "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI",
    "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
    "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}

# Feature flags are searched for in the "Features" column.
FEATURE_PATTERNS = {
    "24/7 Access": r"24\s*/\s*7",
    "WiFi": r"wi-?\s?fi",
    "Parking": r"parking",
    "Food Truck Friendly": r"food truck",
    "Temperature Controlled": r"temperature[- ]controlled",
    "Teaching Kitchen": r"teaching kitchen",
    "Event Space": r"event space",
    "Demo Kitchen": r"demo k(?:itchen|tichen)",
    "Retail Outlet": r"retail",
    "Vegan Friendly": r"vegan",
    "Gluten-Free Facility": r"gluten[- ]free",
    "Allergen-Free Facility": r"allergen[- ]free",
    "USDA Certified Room": r"usda",
    "Private / Pod Units": r"private\s*/\s*pod|private kitchens?|pod units",
    "Loading Dock": r"loading dock",
}

# Service flags are searched for in the "Additional Services" column.
SERVICE_PATTERNS = {
    "Dry Storage": r"\bdry\b",
    "Cold Storage": r"\bcold\b|refrigerat|walk-in cool",
    "Freezer Storage": r"freez",
    "Warehouse Storage": r"warehouse",
    "Business Consulting": r"consult",
    "Incubation": r"incubat",
    "Co-Packing": r"co-?\s?packing|contract manufactur",
    "Distribution Support": r"distribution",
}

# Lease flags are searched for in "Lease" + "Lease Details".
LEASE_PATTERNS = {
    "Pay As You Go / Hourly": r"pay[- ]as[- ]you[- ]go|hourly|by the shift|one[- ]time",
    "Month-to-Month": r"month[- ]to[- ]month|flexible",
    "Annual / Long-Term": r"annual|1-year|2[- ]year|more than 2|long[- ]term|3\+ year",
}

FEATURE_COLUMNS = list(FEATURE_PATTERNS)
SERVICE_COLUMNS = list(SERVICE_PATTERNS)
LEASE_COLUMNS = list(LEASE_PATTERNS)

# Fields used to judge how complete each listing is.
COVERAGE_FIELDS = {
    "Address": "address",
    "Square footage": "square_footage_raw",
    "Pricing": "pricing_raw",
    "Lease terms": "lease_details",
    "Features": "features_raw",
    "Services": "services_raw",
    "Equipment": "equipment_raw",
    "Website": "url",
}


# ---------------------------------------------------------------------------
# Small parsing helpers
# ---------------------------------------------------------------------------
def _text(value) -> str:
    """Return a stripped string, or '' for missing values."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    if pd.isna(value):
        return ""
    return str(value).strip()


def _number(value: str) -> float:
    return float(value.replace(",", ""))


def parse_square_footage(value) -> tuple[float, float]:
    """'4000' -> (4000, 4000); '200-900 / kitchen' -> (200, 900); text -> NaN."""
    text = _text(value)
    numbers = [_number(n) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)]
    numbers = [n for n in numbers if n >= 50]  # ignore stray small numbers
    if not numbers:
        return np.nan, np.nan
    return min(numbers), max(numbers)


HOURLY_RE = re.compile(
    r"\$\s?(\d[\d,]*(?:\.\d+)?)"                 # $35
    r"(?:\s*(?:-|–|to)\s*\$?\s?(\d[\d,]*(?:\.\d+)?))?"  # optional -$50
    r"\s*(?:/|per|an|a)\s*(?:hour|hr)\b",
    re.IGNORECASE,
)
HOURLY_START_RE = re.compile(
    r"(?:start(?:s|ing)?\s+(?:at\s+)?)\$\s?(\d[\d,]*(?:\.\d+)?)\s*(?:/|per|an|a)\s*(?:hour|hr)",
    re.IGNORECASE,
)
MONTHLY_RE = re.compile(
    r"\$\s?(\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*(?:-|–|to)\s*\$?\s?\d[\d,]*(?:\.\d+)?)?"   # optional range: take the low end
    r"(?:\s*(?:/\s*|per\s+|a\s+)?(?:month|mo)\b|\s+monthly\b)",
    re.IGNORECASE,
)
MONTHLY_PREFIX_RE = re.compile(
    r"monthly(?:\s+(?:flat rate|rent|license fee|fee))?\s*:?\s*\$\s?(\d[\d,]*(?:\.\d+)?)",
    re.IGNORECASE,
)


def parse_hourly_rate(value) -> float:
    """Lowest hourly rate mentioned in the text, e.g. '$20-$30/hour' -> 20."""
    text = _text(value)
    rates = []
    for low, high in HOURLY_RE.findall(text):
        rates.append(_number(low))
        if high:
            rates.append(_number(high))
    rates += [_number(r) for r in HOURLY_START_RE.findall(text)]
    rates = [r for r in rates if 5 <= r <= 500]
    return min(rates) if rates else np.nan


def parse_monthly_rate(value) -> float:
    """Lowest monthly price mentioned in the text, e.g. '$1500/month' -> 1500."""
    text = _text(value)
    rates = [_number(r) for r in MONTHLY_RE.findall(text)]
    rates += [_number(r) for r in MONTHLY_PREFIX_RE.findall(text)]
    # Below ~$150/month is a membership or storage fee, not kitchen rent.
    rates = [r for r in rates if 150 <= r <= 50000]
    return min(rates) if rates else np.nan


# "5 hour minimum", "4-hr min", "3 hr minimum". The text between the hours and
# "min" may not mention a month: "20-hour monthly minimum" is a monthly
# commitment, not a booking length.
MIN_BOOKING_RE = re.compile(
    r"(\d+(?:\.\d+)?)[\s-]*(?:hours?|hrs?)\b([^.;,\n]{0,12}?)\bmin(?:imum)?\b",
    re.IGNORECASE,
)
MAX_BOOKING_MINIMUM_HOURS = 12  # larger numbers are membership minimums, not bookings


def parse_min_booking_hours(*values) -> float:
    """Smallest per-booking minimum (hours) found in the given texts, else NaN."""
    text = " ".join(_text(v) for v in values)
    hours = []
    for number, gap in MIN_BOOKING_RE.findall(text):
        if re.search(r"month|day|week|year", gap, re.IGNORECASE):
            continue
        hours.append(float(number))
    hours = [h for h in hours if 0 < h <= MAX_BOOKING_MINIMUM_HOURS]
    return min(hours) if hours else np.nan


def find_url(value) -> str:
    match = re.search(r"https?://\S+", _text(value))
    return match.group(0) if match else ""


def clean_url(value) -> str:
    url = _text(value)
    if not url:
        return ""
    url = re.sub(r"[?&]utm_source=chatgpt\.com", "", url)
    if not url.startswith("http"):
        url = "https://" + url
    return url


def parse_city(address: str) -> str:
    """'10 Garden Street, Danvers, MA 01923, USA' -> 'Danvers'."""
    match = re.search(r",\s*([^,]+?),\s*[A-Z]{2}\s*\d{5}", address)
    if match:
        return match.group(1).strip()
    return ""


def flag_matches(text: str, patterns: dict) -> dict:
    lowered = text.lower()
    return {label: bool(re.search(pattern, lowered)) for label, pattern in patterns.items()}


def geocode_key(address: str, name: str, state: str) -> str:
    """Stable key used to join cached coordinates back onto kitchens."""
    if address:
        return re.sub(r"\s+", " ", address.lower()).strip()
    return f"{name.lower()}|{state.lower()}"


def geocode_queries(address: str, state: str) -> list[tuple[str, str]]:
    """
    Search strings to try in order, each with a precision label.
    1. the full address
    2. the address without suite/unit numbers (geocoders often choke on those)
    3. city + state + ZIP only (approximate pin)
    """
    queries = []
    if not address:
        return queries

    full = address
    if not re.search(r"\b[A-Z]{2}\b\s*\d{5}", address) and state:
        full = f"{address}, {state}"
    queries.append((full, "Street address"))

    unitless = re.sub(
        r"(?:,\s*)?(?:\b(?:ste|suite|unit|apt|bldg|building)\b\.?\s*#?\s*[\w-]+|#\s*[\w-]+)",
        "",
        full,
        flags=re.IGNORECASE,
    )
    unitless = re.sub(r"\s*,\s*,", ",", unitless).strip(" ,")
    if unitless != full:
        queries.append((unitless, "Street address"))

    city_match = re.search(r",\s*([^,]+?),\s*([A-Z]{2})\s*(\d{5})", address)
    if city_match:
        city, st_abbr, zip_code = city_match.groups()
        queries.append((f"{city}, {st_abbr} {zip_code}, USA", "City / ZIP (approximate)"))
    return queries


# ---------------------------------------------------------------------------
# Main loader
# ---------------------------------------------------------------------------
def load_raw(path: Path = RAW_XLSX) -> pd.DataFrame:
    raw = pd.read_excel(path, sheet_name=0)
    raw.columns = raw.columns.str.strip()
    return raw


def clean_kitchens(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.rename(columns={
        "Name": "name",
        "State": "state",
        "Address": "address",
        "Square Footage": "square_footage_raw",
        "Shared Space": "shared_space_raw",
        "Private Space": "private_space_raw",
        "Membership": "membership",
        "Pricing Rate": "pricing_raw",
        "Shelving": "storage_pricing",
        "Lease": "lease",
        "Lease Details": "lease_details",
        "Features": "features_raw",
        "Additional Services": "services_raw",
        "Equipment": "equipment_raw",
        "Url": "url",
        "Additional Info": "additional_info",
    }).copy()

    text_cols = [c for c in df.columns if c not in ("shared_space_raw",)]
    for col in text_cols:
        df[col] = df[col].map(_text)

    # Drop repeated listings (same name + address), keeping the most complete row.
    df["_filled"] = (df[text_cols] != "").sum(axis=1)
    df = (
        df.sort_values("_filled", ascending=False)
        .drop_duplicates(subset=["name", "address"], keep="first")
        .sort_index()
        .drop(columns="_filled")
        .reset_index(drop=True)
    )

    df["kitchen_id"] = [f"K{i + 1:03d}" for i in range(len(df))]
    df["state_abbr"] = df["state"].map(STATE_ABBR).fillna(df["state"])
    df["city"] = df["address"].map(parse_city)
    df["location_label"] = np.where(
        df["city"] != "", df["city"] + ", " + df["state_abbr"], df["state"]
    )
    df["region"] = np.where(df["state"] == "Massachusetts", "Massachusetts", "Other states")
    df["url"] = df["url"].map(clean_url)

    # Size
    sqft = df["square_footage_raw"].map(parse_square_footage)
    df["sqft_min"] = [s[0] for s in sqft]
    df["sqft_max"] = [s[1] for s in sqft]

    # Space
    shared = pd.to_numeric(df["shared_space_raw"], errors="coerce")
    df["shared_space"] = np.select(
        [shared > 0, shared == 0], ["Yes", "No"], default="Not listed"
    )
    df["private_units"] = pd.to_numeric(df["private_space_raw"], errors="coerce")

    # Pricing
    df["hourly_rate_min"] = df["pricing_raw"].map(parse_hourly_rate)
    df["monthly_rate_min"] = df["pricing_raw"].map(parse_monthly_rate)
    df["min_booking_hours"] = [
        parse_min_booking_hours(p, l)
        for p, l in zip(df["pricing_raw"], df["lease_details"])
    ]
    df["pricing_link"] = df["pricing_raw"].map(find_url)
    has_text = df["pricing_raw"] != ""
    df["pricing_status"] = np.select(
        [
            df["hourly_rate_min"].notna(),
            df["monthly_rate_min"].notna(),
            df["pricing_link"] != "",
            has_text,
        ],
        ["Hourly rate listed", "Monthly rate listed", "Pricing sheet link", "Other / by inquiry"],
        default="Not listed",
    )

    # Feature, service, and lease flags
    for source, patterns in (
        ("features_raw", FEATURE_PATTERNS),
        ("services_raw", SERVICE_PATTERNS),
    ):
        flags = df[source].map(lambda t: flag_matches(t, patterns)).apply(pd.Series)
        df[list(patterns)] = flags

    lease_text = df["lease"] + " " + df["lease_details"]
    lease_flags = lease_text.map(lambda t: flag_matches(t, LEASE_PATTERNS)).apply(pd.Series)
    df[LEASE_COLUMNS] = lease_flags

    df["feature_count"] = df[FEATURE_COLUMNS].sum(axis=1)
    df["service_count"] = df[SERVICE_COLUMNS].sum(axis=1)
    df["equipment_count"] = df["equipment_raw"].map(
        lambda t: len([e for e in re.split(r"[,;\n]", t) if e.strip()]) if t else 0
    )

    filled = pd.DataFrame({label: df[col] != "" for label, col in COVERAGE_FIELDS.items()})
    df["completeness"] = (filled.mean(axis=1) * 100).round(0)

    df["geocode_key"] = [
        geocode_key(a, n, s) for a, n, s in zip(df["address"], df["name"], df["state"])
    ]
    return df


def attach_coordinates(df: pd.DataFrame) -> pd.DataFrame:
    """Join cached geocoder results, then apply any manual overrides."""
    df = df.copy()
    df["latitude"] = np.nan
    df["longitude"] = np.nan
    df["geocode_level"] = "Not geocoded"

    if COORDS_CSV.exists():
        coords = pd.read_csv(COORDS_CSV, dtype={"geocode_key": str})
        coords = coords.drop_duplicates("geocode_key", keep="last")
        df = df.drop(columns=["latitude", "longitude", "geocode_level"]).merge(
            coords[["geocode_key", "latitude", "longitude", "geocode_level"]],
            on="geocode_key",
            how="left",
        )
        df["geocode_level"] = df["geocode_level"].fillna("Not geocoded")

    if MANUAL_COORDS_CSV.exists():
        manual = pd.read_csv(MANUAL_COORDS_CSV)
        manual.columns = manual.columns.str.strip().str.lower()
        for _, row in manual.iterrows():
            mask = df["name"].str.lower() == str(row["name"]).strip().lower()
            df.loc[mask, "latitude"] = row["latitude"]
            df.loc[mask, "longitude"] = row["longitude"]
            df.loc[mask, "geocode_level"] = "Manual"

    df.loc[df["latitude"].isna(), "geocode_level"] = "Not geocoded"
    return df


def miles_between(lat, lon, center: tuple[float, float]):
    """Straight-line (haversine) distance in miles from each point to `center`."""
    lat1, lon1 = np.radians(lat), np.radians(lon)
    lat2, lon2 = np.radians(center[0]), np.radians(center[1])
    a = (np.sin((lat2 - lat1) / 2) ** 2
         + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2)
    return 3958.8 * 2 * np.arcsin(np.sqrt(a))


def assign_focus_region(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add `focus_region`: metros by distance from downtown (the
    nearest one if a large radius makes two overlap); city names in the address
    for kitchens without coordinates; everything else is "Other".
    """
    df = df.copy()
    distances = pd.DataFrame(
        {area: miles_between(df["latitude"], df["longitude"], center)
         for area, center in METRO_CENTERS.items()},
        index=df.index,
    )
    within = distances.where(distances <= FOCUS_RADIUS_MILES)

    region = pd.Series("Other", index=df.index)
    has_match = within.notna().any(axis=1)
    region[has_match] = within[has_match].idxmin(axis=1)

    for area, (state, cities) in FALLBACK_CITIES.items():
        names = "|".join(re.escape(c) for c in cities)
        in_city = df["address"].str.contains(
            rf"(?:^|,)\s*(?:{names})\s*(?:,|$)", case=False, regex=True
        )
        region[df["latitude"].isna() & (df["state"] == state) & in_city] = area

    df["focus_region"] = region
    return df


def load_area_costs(path: Path = AREA_COSTS_CSV) -> pd.DataFrame:
    """
    Cost of living and commercial rent for each focus area, indexed by area.
    Blank or TODO numbers become NaN. The source, source_url and as_of_date
    cells hold two entries, "cost of living | rent", which are split here.
    """
    costs = pd.read_csv(path, dtype=str).fillna("")
    unknown = set(costs["area"]) - set(FOCUS_AREAS)
    if unknown or costs["area"].duplicated().any():
        raise ValueError(
            f"{path.name}: 'area' must be unique and one of {list(FOCUS_AREAS)}; "
            f"got {costs['area'].tolist()}"
        )
    costs = costs.set_index("area").reindex(list(FOCUS_AREAS)).fillna("")

    for column in ("cost_of_living_index", "rent_low_per_sqft_year",
                   "rent_high_per_sqft_year"):
        text = costs[column].str.strip().replace({"TODO": ""})
        costs[column] = pd.to_numeric(text.replace("", np.nan))  # typos raise

    low, high = costs["rent_low_per_sqft_year"], costs["rent_high_per_sqft_year"]
    if (low > high).any():
        raise ValueError(f"{path.name}: a rent low is above its high")
    # Midpoint of range; NaN unless both ends are filled in.
    costs["rent_mid_per_sqft_year"] = (low + high) / 2

    for column in ("source", "source_url", "as_of_date"):
        parts = costs[column].str.split("|", n=1)
        costs[f"col_{column}"] = parts.str[0].fillna("").str.strip()
        costs[f"rent_{column}"] = parts.str[1].fillna("").str.strip()
    return costs


def attach_area_costs(df: pd.DataFrame, costs: pd.DataFrame) -> pd.DataFrame:
    """Join area costs by focus_region and add the two cost measures."""
    df = df.copy()
    for column in ("cost_of_living_index", "rent_low_per_sqft_year",
                   "rent_high_per_sqft_year", "rent_mid_per_sqft_year"):
        df[column] = df["focus_region"].map(costs[column]).astype(float)

    # Rough: the listed sq ft is often the whole facility, not the rented space.
    df["kitchen_monthly_cost_per_sqft"] = df["monthly_rate_min"] / df["sqft_min"]
    # The starting hourly rate in "national average" dollars.
    df["hourly_rate_col_adjusted"] = (
        df["hourly_rate_min"] / (df["cost_of_living_index"] / 100)
    )
    return df


def load_kitchens(path: Path = RAW_XLSX, costs: pd.DataFrame | None = None) -> pd.DataFrame:
    df = attach_coordinates(clean_kitchens(load_raw(path)))
    if costs is None:
        costs = load_area_costs()
    return attach_area_costs(assign_focus_region(df), costs)


def region_summary(data: pd.DataFrame) -> dict:
    """
    Headline numbers for one group of kitchens. Each median or share is NaN when
    it would rest on fewer than MIN_KITCHENS_FOR_STAT kitchens.
    """
    summary = {"kitchens": len(data)}
    for key, column in (
        ("hourly", "hourly_rate_min"),
        ("hourly_adjusted", "hourly_rate_col_adjusted"),
        ("monthly", "monthly_rate_min"),
        ("sqft", "sqft_min"),
    ):
        values = data[column].dropna()
        summary[f"{key}_n"] = len(values)
        summary[key] = values.median() if len(values) >= MIN_KITCHENS_FOR_STAT else np.nan

    enough = len(data) >= MIN_KITCHENS_FOR_STAT
    summary["access_24_7"] = data["24/7 Access"].mean() * 100 if enough else np.nan
    for key, columns in (("top_features", FEATURE_COLUMNS), ("top_services", SERVICE_COLUMNS)):
        counts = data[columns].sum().sort_values(ascending=False, kind="stable")
        summary[key] = [(name, int(n)) for name, n in counts.head(3).items() if n > 0]
    return summary


# ---------------------------------------------------------------------------
# Filtering (shared by both dashboard pages)
# ---------------------------------------------------------------------------
def apply_filters(
    df: pd.DataFrame,
    states=None,
    search: str = "",
    features=None,
    services=None,
    lease_options=None,
    pricing_only: bool = False,
    max_hourly_rate: float | None = None,
) -> pd.DataFrame:
    out = df
    if states:
        out = out[out["state"].isin(states)]
    if search:
        needle = search.strip().lower()
        haystack = (
            out["name"] + " " + out["address"] + " " + out["equipment_raw"] + " "
            + out["features_raw"] + " " + out["services_raw"]
        ).str.lower()
        out = out[haystack.str.contains(needle, regex=False)]
    for col in features or []:
        out = out[out[col]]
    for col in services or []:
        out = out[out[col]]
    if lease_options:
        out = out[out[list(lease_options)].any(axis=1)]
    if pricing_only:
        out = out[out["hourly_rate_min"].notna()]
        if max_hourly_rate is not None:
            out = out[out["hourly_rate_min"] <= max_hourly_rate]
    return out
