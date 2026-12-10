"""
Commissary Kitchen Map - Streamlit dashboard

Run with:
    streamlit run app.py

Page 1 (Kitchen Map): interactive map + details for any kitchen you click.
Page 2 (Insights & Compare): what kitchens offer, what they cost, and a
side-by-side comparison of up to three kitchens.
Page 3 (Regions & Cost): Boston against four focus regions, with cost of
living and commercial rent from Data/Raw/area_costs.csv.
"""

import html
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from kitchen_data import (
    COVERAGE_FIELDS,
    FEATURE_COLUMNS,
    FOCUS_AREAS,
    FOCUS_RADIUS_MILES,
    LEASE_COLUMNS,
    MIN_KITCHENS_FOR_STAT,
    RAW_XLSX,
    SERVICE_COLUMNS,
    apply_filters,
    load_area_costs,
    load_kitchens,
    region_summary,
)

# ---------------------------------------------------------------------------
# Page setup and shared styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Commissary Kitchen Map",
    page_icon=":material/restaurant:",
    layout="wide",
)

BLUE = "#257de0"
ORANGE = "#f47230"
GRAY = "#9c9c9c"
SEQUENTIAL = ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]

st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem;}
    .chip {
        display: inline-block; padding: 2px 10px; margin: 0 6px 6px 0;
        border-radius: 999px; font-size: 0.82rem;
        background: rgba(37,125,224,0.10); border: 1px solid rgba(37,125,224,0.35);
    }
    .chip.muted {background: transparent; border-color: rgba(128,128,128,0.35); opacity: 0.65;}
    .detail-label {font-size: 0.78rem; opacity: 0.65; margin-bottom: 0;}
    .detail-value {margin-top: 0; margin-bottom: 0.6rem;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner="Loading kitchen data...")
def get_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    costs = load_area_costs()
    return load_kitchens(costs=costs), costs


df, area_costs = get_data()


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def money(value, suffix="") -> str:
    if pd.isna(value):
        return "—"
    fmt = f"${value:,.2f}" if value % 1 else f"${value:,.0f}"
    return fmt + suffix


def sqft_label(row) -> str:
    if pd.isna(row["sqft_min"]):
        return row["square_footage_raw"] or "Not listed"
    if row["sqft_min"] == row["sqft_max"]:
        return f"{row['sqft_min']:,.0f} sq ft"
    return f"{row['sqft_min']:,.0f}–{row['sqft_max']:,.0f} sq ft"


def price_label(row) -> str:
    parts = []
    if pd.notna(row["hourly_rate_min"]):
        parts.append(f"from {money(row['hourly_rate_min'], '/hr')}")
    if pd.notna(row["monthly_rate_min"]):
        parts.append(f"from {money(row['monthly_rate_min'], '/mo')}")
    if parts:
        return " · ".join(parts)
    return {
        "Pricing sheet link": "See pricing sheet",
        "Other / by inquiry": "By inquiry / other",
    }.get(row["pricing_status"], "Not listed")


def chips(labels, muted=False) -> str:
    cls = "chip muted" if muted else "chip"
    return "".join(f'<span class="{cls}">{html.escape(l)}</span>' for l in labels)


def detail(label: str, value: str) -> None:
    value = html.escape(value or "Not listed").replace("\n", "<br>")
    st.markdown(
        f'<p class="detail-label">{label}</p><p class="detail-value">{value}</p>',
        unsafe_allow_html=True,
    )


def style_fig(fig: go.Figure, height: int = 360) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=20, t=10, b=10),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(size=13),
        hoverlabel=dict(font_size=13),
        showlegend=False,
    )
    fig.update_xaxes(showgrid=True, gridcolor="rgba(128,128,128,0.15)", zeroline=False)
    fig.update_yaxes(showgrid=False, zeroline=False)
    return fig


df["price_label"] = df.apply(price_label, axis=1)
df["sqft_label"] = df.apply(sqft_label, axis=1)


# ---------------------------------------------------------------------------
# Sidebar filters (apply to all pages)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Filters")
    state_options = df["state"].value_counts().index.tolist()
    sel_states = st.multiselect(
        "State", state_options, placeholder="All states",
        help="States are listed from most to fewest kitchens.",
    )
    search = st.text_input(
        "Search", placeholder="Name, city, or equipment (e.g. blast chiller)"
    )
    sel_features = st.multiselect("Must have these features", FEATURE_COLUMNS)
    sel_services = st.multiselect("Must offer these services", SERVICE_COLUMNS)
    sel_lease = st.multiselect(
        "Lease options (any of)", LEASE_COLUMNS,
        help="Based on the Lease and Lease Details columns.",
    )
    pricing_only = st.toggle("Only kitchens with a listed hourly rate")
    max_rate = None
    if pricing_only:
        top = int(np.ceil(df["hourly_rate_min"].max() / 5) * 5)
        max_rate = st.slider("Max starting hourly rate ($)", 5, top, min(60, top), step=5)

    st.divider()
    st.caption(
        f"Source: Commissary Kitchen spreadsheet · {len(df)} unique kitchens "
        f"in {df['state'].nunique()} states."
    )

filtered = apply_filters(
    df,
    states=sel_states,
    search=search,
    features=sel_features,
    services=sel_services,
    lease_options=sel_lease,
    pricing_only=pricing_only,
    max_hourly_rate=max_rate,
)


def kpi_row(data: pd.DataFrame) -> None:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Kitchens", f"{len(data)}", help=f"of {len(df)} in the spreadsheet")
    c2.metric("States", data["state"].nunique())
    c3.metric("In Massachusetts", int((data["state"] == "Massachusetts").sum()))
    rates = data["hourly_rate_min"].dropna()
    c4.metric(
        "Median starting rate",
        money(rates.median(), "/hr") if len(rates) else "—",
        help=f"Lowest listed hourly rate per kitchen; {len(rates)} kitchens list one.",
    )
    share = data["24/7 Access"].mean() * 100 if len(data) else 0
    c5.metric("Offer 24/7 access", f"{share:.0f}%")


def empty_state() -> None:
    st.info("No kitchens match these filters. Try removing a filter in the sidebar.")


# ---------------------------------------------------------------------------
# Page 1: Map
# ---------------------------------------------------------------------------
def map_zoom(lat: pd.Series, lon: pd.Series) -> tuple[dict, float]:
    center = dict(lat=float((lat.min() + lat.max()) / 2), lon=float((lon.min() + lon.max()) / 2))
    span = max(lat.max() - lat.min(), (lon.max() - lon.min()) / 1.8, 0.02)
    zoom = float(np.clip(np.log2(170 / span) - 0.3, 2.5, 14))
    return center, zoom


def build_map(data: pd.DataFrame, color_by: str, height: int = 560,
              click_hint: bool = True) -> go.Figure:
    hover = (
        "<b>%{customdata[1]}</b><br>"
        "%{customdata[2]}<br><br>"
        "Size: %{customdata[3]}<br>"
        "Pricing: %{customdata[4]}<br>"
        "Features listed: %{customdata[5]}<br>"
        "Services listed: %{customdata[6]}"
        + ("<br><i>Click for full details</i>" if click_hint else "")
        + "<extra></extra>"
    )
    custom = data[
        ["kitchen_id", "name", "location_label", "sqft_label", "price_label",
         "feature_count", "service_count"]
    ].to_numpy()

    fig = go.Figure()
    if color_by == "Massachusetts vs. other states":
        for region, color in (("Massachusetts", BLUE), ("Other states", ORANGE)):
            part = data[data["region"] == region]
            fig.add_trace(go.Scattermap(
                lat=part["latitude"], lon=part["longitude"], mode="markers",
                marker=dict(size=12, color=color, opacity=0.85),
                customdata=custom[data["region"].to_numpy() == region],
                hovertemplate=hover, name=region,
            ))
        fig.update_layout(showlegend=True, legend=dict(
            orientation="h", yanchor="bottom", y=1.01, x=0, bgcolor="rgba(0,0,0,0)"))
    elif color_by == "Starting hourly rate":
        has = data["hourly_rate_min"].notna().to_numpy()
        fig.add_trace(go.Scattermap(
            lat=data.loc[~has, "latitude"], lon=data.loc[~has, "longitude"], mode="markers",
            marker=dict(size=9, color=GRAY, opacity=0.6),
            customdata=custom[~has], hovertemplate=hover, name="No hourly rate listed",
        ))
        fig.add_trace(go.Scattermap(
            lat=data.loc[has, "latitude"], lon=data.loc[has, "longitude"], mode="markers",
            marker=dict(
                size=13, opacity=0.95, color=data.loc[has, "hourly_rate_min"],
                colorscale=SEQUENTIAL, cmin=10, cmax=60,
                colorbar=dict(title="$/hr", thickness=12, len=0.6),
            ),
            customdata=custom[has], hovertemplate=hover, name="Starting $/hr",
        ))
    else:
        fig.add_trace(go.Scattermap(
            lat=data["latitude"], lon=data["longitude"], mode="markers",
            marker=dict(size=12, color=BLUE, opacity=0.85),
            customdata=custom, hovertemplate=hover, name="Kitchen",
        ))

    center, zoom = map_zoom(data["latitude"], data["longitude"])
    fig.update_layout(
        map=dict(style="carto-positron", center=center, zoom=zoom),
        margin=dict(l=0, r=0, t=0, b=0),
        height=height,
        hoverlabel=dict(bgcolor="white", font_size=13, font_color="#191919"),
    )
    return fig


def kitchen_detail(row: pd.Series) -> None:
    st.subheader(row["name"])
    caption = row["address"] or row["state"]
    if row["geocode_level"] == "City / ZIP (approximate)":
        caption += " · map pin is approximate (city/ZIP)"
    st.caption(caption)

    left, mid, right = st.columns([1, 1, 1.2])
    with left:
        detail("Starting price", row["price_label"])
        detail("Pricing details", row["pricing_raw"])
        if row["membership"]:
            detail("Membership", row["membership"])
        if row["storage_pricing"]:
            detail("Storage pricing", row["storage_pricing"])
    with mid:
        detail("Size", row["sqft_label"])
        detail("Shared kitchen space", row["shared_space"])
        private = row["private_space_raw"] or "Not listed"
        detail("Private kitchen units", private)
        detail("Lease terms", row["lease_details"] or row["lease"])
        if row["url"]:
            st.link_button("Visit website", row["url"], icon=":material/open_in_new:")
        if row["pricing_link"]:
            st.link_button("Open pricing sheet", row["pricing_link"],
                           icon=":material/request_quote:")
    with right:
        st.markdown('<p class="detail-label">Features</p>', unsafe_allow_html=True)
        have = [f for f in FEATURE_COLUMNS if row[f]]
        st.markdown(chips(have) if have else "Not listed", unsafe_allow_html=True)
        st.markdown('<p class="detail-label">Services</p>', unsafe_allow_html=True)
        have = [s for s in SERVICE_COLUMNS if row[s]]
        st.markdown(chips(have) if have else "Not listed", unsafe_allow_html=True)
        with st.expander(f"Equipment ({row['equipment_count']} items)"):
            st.write(row["equipment_raw"] or "Not listed")
        if row["additional_info"]:
            with st.expander("Additional info"):
                st.write(row["additional_info"])

    st.caption(f"Listing completeness: {row['completeness']:.0f}% of key fields filled in.")


def table_view(data: pd.DataFrame, key: str) -> None:
    show = data[[
        "name", "location_label", "state", "price_label", "hourly_rate_min",
        "sqft_min", "feature_count", "service_count", "url",
    ]].rename(columns={
        "name": "Kitchen", "location_label": "Location", "state": "State",
        "price_label": "Pricing", "hourly_rate_min": "Starting $/hr",
        "sqft_min": "Sq ft", "feature_count": "Features",
        "service_count": "Services", "url": "Website",
    })
    st.dataframe(
        show,
        hide_index=True,
        use_container_width=True,
        column_config={
            "Starting $/hr": st.column_config.NumberColumn(format="$%.2f"),
            "Sq ft": st.column_config.NumberColumn(format="%d"),
            "Features": st.column_config.ProgressColumn(
                min_value=0, max_value=len(FEATURE_COLUMNS), format="%d"),
            "Services": st.column_config.ProgressColumn(
                min_value=0, max_value=len(SERVICE_COLUMNS), format="%d"),
            "Website": st.column_config.LinkColumn(display_text="Open"),
        },
        key=key,
    )


def map_page() -> None:
    st.title("Commissary Kitchen Map")
    st.caption(
        "Where commissary kitchens are and what they offer. Hover a pin for a "
        "summary, click it for full details. Use the sidebar to filter."
    )
    kpi_row(filtered)

    if filtered.empty:
        empty_state()
        return

    mapped = filtered[filtered["latitude"].notna()]
    unmapped = filtered[filtered["latitude"].isna()]

    if df["latitude"].isna().all():
        st.warning(
            "Kitchen locations haven't been geocoded yet. In your terminal, run "
            "`python prepare_data.py` once (about 3–5 minutes), then refresh this page.",
            icon=":material/location_off:",
        )
    else:
        color_by = st.segmented_control(
            "Color pins by",
            ["Single color", "Massachusetts vs. other states", "Starting hourly rate"],
            default="Single color",
        ) or "Single color"
        if mapped.empty:
            st.info("None of the matching kitchens have map coordinates yet.")
        else:
            event = st.plotly_chart(
                build_map(mapped, color_by),
                use_container_width=True,
                on_select="rerun",
                selection_mode="points",
                key="kitchen_map",
                config={"scrollZoom": True, "displaylogo": False},
            )
            points = (event or {}).get("selection", {}).get("points", [])
            if points and points[0].get("customdata"):
                clicked = points[0]["customdata"][0]
                if st.session_state.get("_last_click") != clicked:
                    st.session_state["_last_click"] = clicked
                    st.session_state["detail_kitchen"] = clicked

    if len(unmapped):
        with st.expander(f"{len(unmapped)} matching kitchen(s) not shown on the map"):
            st.caption(
                "These addresses couldn't be geocoded. Add coordinates in "
                "Data/Raw/manual_coordinates.csv (name, latitude, longitude) to place them."
            )
            st.dataframe(unmapped[["name", "state", "address"]], hide_index=True,
                         use_container_width=True)

    st.divider()
    options = filtered.sort_values("name")["kitchen_id"].tolist()
    names = dict(zip(filtered["kitchen_id"], filtered["name"] + " — " + filtered["location_label"]))
    if st.session_state.get("detail_kitchen") not in options:
        st.session_state["detail_kitchen"] = options[0]
    chosen = st.selectbox(
        "Kitchen details", options, format_func=names.get, key="detail_kitchen",
        help="Click a pin on the map or pick a kitchen here.",
    )
    kitchen_detail(filtered.set_index("kitchen_id").loc[chosen].copy())

    st.divider()
    st.subheader("All matching kitchens")
    table_view(filtered, key="map_table")
    st.download_button(
        "Download filtered list (CSV)",
        filtered.drop(columns=["geocode_key"]).to_csv(index=False).encode("utf-8"),
        file_name="commissary_kitchens_filtered.csv",
        mime="text/csv",
        icon=":material/download:",
    )


# ---------------------------------------------------------------------------
# Page 2: Insights & Compare
# ---------------------------------------------------------------------------
def share_bar(data: pd.DataFrame, columns: list[str], height: int) -> go.Figure:
    counts = data[columns].sum()
    shares = (counts / len(data) * 100).sort_values()
    fig = go.Figure(go.Bar(
        x=shares.values, y=shares.index, orientation="h",
        marker=dict(color=BLUE, cornerradius=4),
        text=[f"{v:.0f}%" for v in shares.values], textposition="outside",
        customdata=counts[shares.index].values,
        hovertemplate="<b>%{y}</b><br>%{x:.0f}% of kitchens (%{customdata})<extra></extra>",
    ))
    fig.update_xaxes(range=[0, 115], ticksuffix="%", title=None)
    return style_fig(fig, height)


def insights_page() -> None:
    st.title("Insights & Compare")
    st.caption(
        "Summary of the kitchens matching your sidebar filters. Percentages are "
        "out of the kitchens shown. Features are only counted when a listing mentions them."
    )
    kpi_row(filtered)
    if filtered.empty:
        empty_state()
        return

    # Row 1: where + what it costs
    a, b = st.columns(2)
    with a:
        st.subheader("Kitchens by state")
        counts = filtered["state"].value_counts().sort_values()
        fig = go.Figure(go.Bar(
            x=counts.values, y=counts.index, orientation="h",
            marker=dict(color=BLUE, cornerradius=4),
            text=counts.values, textposition="outside",
            hovertemplate="<b>%{y}</b><br>%{x} kitchens<extra></extra>",
        ))
        fig.update_xaxes(range=[0, counts.max() * 1.15], title=None)
        st.plotly_chart(style_fig(fig, max(240, 40 * len(counts) + 40)),
                        use_container_width=True)

    with b:
        st.subheader("Starting hourly rates")
        rates = filtered.dropna(subset=["hourly_rate_min"])
        if rates.empty:
            st.info("None of the matching kitchens list an hourly rate.")
        else:
            order = rates["state"].value_counts().index.tolist()
            fig = px.strip(
                rates, x="hourly_rate_min", y="state",
                category_orders={"state": order},
                hover_name="name",
                hover_data={"hourly_rate_min": ":$.2f", "state": False},
                labels={"hourly_rate_min": "Starting rate ($/hr)", "state": ""},
            )
            fig.update_traces(marker=dict(color=BLUE, size=10, opacity=0.75))
            med = rates["hourly_rate_min"].median()
            fig.add_vline(x=med, line=dict(color=GRAY, dash="dot", width=1.5),
                          annotation_text=f"Median {money(med)}/hr",
                          annotation_position="top right")
            fig.update_xaxes(tickprefix="$", title="Starting rate ($/hr)")
            st.plotly_chart(style_fig(fig, max(240, 40 * len(order) + 80)),
                            use_container_width=True)
            st.caption(
                f"{len(rates)} of {len(filtered)} kitchens list an hourly rate. "
                "Each dot is one kitchen's lowest listed hourly rate; many offer "
                "lower rates with monthly commitments."
            )

    # Row 2: features + services
    c, d = st.columns(2)
    with c:
        st.subheader("Facility features")
        st.plotly_chart(share_bar(filtered, FEATURE_COLUMNS, 520), use_container_width=True)
    with d:
        st.subheader("Services offered")
        st.plotly_chart(share_bar(filtered, SERVICE_COLUMNS, 300), use_container_width=True)
        st.subheader("Lease options")
        st.plotly_chart(share_bar(filtered, LEASE_COLUMNS, 170), use_container_width=True)

    # Row 3: pricing transparency + data coverage
    e, f = st.columns(2)
    with e:
        st.subheader("How pricing is published")
        order = ["Hourly rate listed", "Monthly rate listed", "Pricing sheet link",
                 "Other / by inquiry", "Not listed"]
        status = filtered["pricing_status"].value_counts().reindex(order, fill_value=0)
        fig = go.Figure(go.Bar(
            x=status.values[::-1], y=status.index[::-1], orientation="h",
            marker=dict(color=[BLUE] * 4 + [GRAY], cornerradius=4),
            text=status.values[::-1], textposition="outside",
            hovertemplate="<b>%{y}</b><br>%{x} kitchens<extra></extra>",
        ))
        fig.update_xaxes(range=[0, max(status.max(), 1) * 1.15], title=None)
        st.plotly_chart(style_fig(fig, 260), use_container_width=True)
    with f:
        st.subheader("Data coverage")
        coverage = pd.Series(
            {label: (filtered[col] != "").mean() * 100 for label, col in COVERAGE_FIELDS.items()}
        ).sort_values()
        fig = go.Figure(go.Bar(
            x=coverage.values, y=coverage.index, orientation="h",
            marker=dict(color=BLUE, cornerradius=4),
            text=[f"{v:.0f}%" for v in coverage.values], textposition="outside",
            hovertemplate="<b>%{y}</b><br>listed for %{x:.0f}% of kitchens<extra></extra>",
        ))
        fig.update_xaxes(range=[0, 115], ticksuffix="%", title=None)
        st.plotly_chart(style_fig(fig, 300), use_container_width=True)
        st.caption("Share of kitchens whose listing has each field filled in, "
                   "useful for deciding which kitchens to follow up with.")

    # Compare
    st.divider()
    st.subheader("Compare kitchens side by side")
    names = dict(zip(filtered["kitchen_id"], filtered["name"] + " — " + filtered["location_label"]))
    picks = st.multiselect(
        "Pick up to 3 kitchens", filtered.sort_values("name")["kitchen_id"].tolist(),
        format_func=names.get, max_selections=3,
    )
    if picks:
        rows = filtered.set_index("kitchen_id").loc[picks]
        table = {
            "Location": rows["location_label"],
            "Starting price": rows["price_label"],
            "Size": rows["sqft_label"],
            "Shared space": rows["shared_space"],
            "Private units": rows["private_space_raw"].replace("", "Not listed"),
            "Lease terms": (rows["lease_details"].where(rows["lease_details"] != "", rows["lease"])
                            .replace("", "Not listed")),
            "Equipment items": rows["equipment_count"].astype(str),
            "Listing completeness": rows["completeness"].map(lambda v: f"{v:.0f}%"),
        }
        for col in FEATURE_COLUMNS + SERVICE_COLUMNS:
            table[col] = rows[col].map({True: "✓", False: "—"})
        compare = pd.DataFrame(table).T
        compare.columns = rows["name"].tolist()
        st.dataframe(compare, use_container_width=True, height=min(38 * len(compare) + 40, 1100))
    else:
        st.caption("Choose kitchens above to see prices, size, lease terms, features, "
                   "and services next to each other.")


# ---------------------------------------------------------------------------
# Page 3: Regions & Cost
# ---------------------------------------------------------------------------
def md_safe(text: str) -> str:
    """Stop Streamlit reading pairs of dollar signs as a math formula."""
    return text.replace("$", "\\$")


def stat(value, formatter) -> str:
    """A formatted median, or "Not listed" when fewer than MIN_KITCHENS_FOR_STAT kitchens back it."""
    if pd.isna(value):
        return "Not listed"
    return formatter(value)


def comparison_table(summaries: dict) -> pd.DataFrame:
    columns = {}
    for area, s in summaries.items():
        columns[FOCUS_AREAS[area]] = {
            "Kitchens": str(s["kitchens"]),
            "Median starting hourly rate": stat(
                s["hourly"], lambda v: money(v, "/hr")),
            "Median starting monthly rate": stat(
                s["monthly"], lambda v: money(v, "/mo")),
            "Median sq ft": stat(s["sqft"], lambda v: f"{v:,.0f}"),
            "With 24/7 access": stat(s["access_24_7"], lambda v: f"{v:.0f}%"),
            "Most common features": ", ".join(
                f"{name} ({n})" for name, n in s["top_features"]) or "—",
            "Most common services": ", ".join(
                f"{name} ({n})" for name, n in s["top_services"]) or "—",
        }
    return pd.DataFrame(columns)


def region_detail(area: str, data: pd.DataFrame, summary: dict) -> None:
    if not (df["focus_region"] == area).any():
        st.info(f"{FOCUS_AREAS[area]}: no kitchens in the data yet.")
        return
    if data.empty:
        empty_state()
        return
    if len(data) < MIN_KITCHENS_FOR_STAT:
        st.warning(f"Only {len(data)} matching kitchen(s) here, too few to summarize.")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Kitchens", summary["kitchens"])
    for column, label, key, formatter in (
        (c2, "Median starting rate", "hourly", lambda v: money(v, "/hr")),
        (c3, "Median monthly rate", "monthly", lambda v: money(v, "/mo")),
        (c4, "Median sq ft", "sqft", lambda v: f"{v:,.0f}"),
    ):
        value = summary[key]
        column.metric(label, formatter(value) if pd.notna(value) else "—")
        column.caption(f"{summary[key + '_n']} of {len(data)} kitchens list one")
    share = summary["access_24_7"]
    c5.metric("Offer 24/7 access", f"{share:.0f}%" if pd.notna(share) else "—")

    left, right = st.columns([1.4, 1])
    with left:
        mapped = data[data["latitude"].notna()]
        if mapped.empty:
            st.info("None of the matching kitchens have map coordinates yet.")
        else:
            st.plotly_chart(
                build_map(mapped, "Single color", height=360, click_hint=False),
                use_container_width=True,
                key=f"region_map_{area}",
                config={"scrollZoom": True, "displaylogo": False},
            )
            if len(mapped) < len(data):
                st.caption(f"{len(data) - len(mapped)} kitchen(s) without coordinates "
                           "are counted but not mapped.")
    with right:
        for title, key in (("Most common features", "top_features"),
                           ("Most common services", "top_services")):
            st.markdown(f'<p class="detail-label">{title}</p>', unsafe_allow_html=True)
            labels = [f"{name} · {n} of {len(data)}" for name, n in summary[key]]
            st.markdown(chips(labels) if labels else "Not listed", unsafe_allow_html=True)


def area_bar(values: pd.Series, formatter, axis_title: str) -> go.Figure:
    """One horizontal bar per focus area; the Boston baseline is orange."""
    labels = [FOCUS_AREAS[a] for a in values.index]
    fig = go.Figure(go.Bar(
        x=values.fillna(0), y=labels, orientation="h",
        marker=dict(color=[ORANGE if a == "Boston" else BLUE for a in values.index],
                    cornerradius=4),
        text=[formatter(v) if pd.notna(v) else "No figure yet" for v in values],
        textposition="outside",
        hovertemplate="<b>%{y}</b><br>%{text}<extra></extra>",
    ))
    top = values.max() if values.notna().any() else 1
    fig.update_xaxes(range=[0, top * 1.25], title=axis_title)
    fig.update_yaxes(autorange="reversed")
    return style_fig(fig, 300)


def rent_range_chart(costs: pd.DataFrame) -> go.Figure:
    """A low-to-high bar for each focus area, with the midpoint of the range marked."""
    labels = [FOCUS_AREAS[a] for a in costs.index]
    low = costs["rent_low_per_sqft_year"]
    high = costs["rent_high_per_sqft_year"]
    mid = costs["rent_mid_per_sqft_year"]
    text = [
        f"{money(lo)}–{money(hi)} (midpoint {money(m)})" if pd.notna(m) else "No figure yet"
        for lo, hi, m in zip(low, high, mid)
    ]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        base=low.fillna(0), x=(high - low).fillna(0), y=labels, orientation="h",
        name="Low to high",
        marker=dict(color=[ORANGE if a == "Boston" else BLUE for a in costs.index],
                    cornerradius=4),
        text=text, textposition="outside",
        hovertemplate="<b>%{y}</b><br>%{text}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=mid, y=labels, mode="markers", name="Midpoint of range",
        marker=dict(symbol="diamond", size=11, color="white",
                    line=dict(color="#191919", width=1.5)),
        customdata=[money(m) if pd.notna(m) else "" for m in mid],
        hovertemplate="<b>%{y}</b><br>Midpoint of range: %{customdata}<extra></extra>",
    ))
    top = high.max() if high.notna().any() else 1
    fig.update_xaxes(range=[0, top * 1.5], tickprefix="$",
                     title="Rent ($ per sq ft per year)")
    fig.update_yaxes(autorange="reversed")
    style_fig(fig, 340)
    fig.update_layout(showlegend=True, legend=dict(
        orientation="h", yanchor="bottom", y=1.01, x=0))
    return fig


def sources_and_notes(summaries: dict) -> None:
    """Every source for the cost section, one line per area, from area_costs.csv."""
    lines = []
    for area, row in area_costs.iterrows():
        parts = []
        for prefix, title in (("col", "Cost of living"), ("rent", "Rent")):
            source, url, date = (row[f"{prefix}_{c}"]
                                 for c in ("source", "source_url", "as_of_date"))
            link = f" ([link]({url}))" if url.startswith("http") else ""
            parts.append(f"{title}: {source or 'source TODO'}, "
                         f"as of {date or 'TODO'}{link}")
        lines.append(f"- **{area}:** " + " · ".join(parts))

    base_lines = [
        f"- **{FOCUS_AREAS[area]}:** {s['kitchens']} kitchens "
        f"(starting hourly rate: {s['hourly_n']}, starting monthly rate: {s['monthly_n']}, "
        f"sq ft: {s['sqft_n']}; 24/7 access: {s['kitchens']})"
        for area, s in summaries.items()
    ]
    saved = datetime.fromtimestamp(RAW_XLSX.stat().st_mtime)
    with st.expander("Sources & notes"):
        st.markdown(md_safe("\n".join(lines)))
        st.markdown("**Kitchens behind each region's figures** (after sidebar filters)")
        st.markdown("\n".join(base_lines))
        st.markdown(md_safe(
            f"- Kitchen rates: Commissary Kitchen spreadsheet, file last saved {saved:%b %d, %Y}.\n"
            "- Rent ranges are market figures, not kitchen prices. The type of space and "
            "lease basis behind them are not recorded yet, so compare regions with care.\n"
            "- Midpoint of range = (low + high) ÷ 2. It is not an average of actual rents.\n"
            "- Adjusted rate = listed rate ÷ (cost of living index ÷ 100). One index "
            "applies to every kitchen in an area.\n"
            "- Sidebar filters change the kitchen figures, not rent or cost of living."
        ))


def rate_comparison(summaries: dict) -> go.Figure:
    labels = [FOCUS_AREAS[a] for a in summaries]
    fig = go.Figure()
    for key, name, color in (("hourly", "Listed rate", BLUE),
                             ("hourly_adjusted", "Cost-of-living adjusted", ORANGE)):
        text = [
            f"${s[key]:,.2f}" if pd.notna(s[key]) else f"{name}: not listed"
            for s in summaries.values()
        ]
        fig.add_trace(go.Bar(
            x=[0 if pd.isna(s[key]) else s[key] for s in summaries.values()],
            y=labels, orientation="h", name=name,
            marker=dict(color=color, cornerradius=4),
            text=text, textposition="outside",
            hovertemplate="<b>%{y}</b><br>" + name + ": %{text}<extra></extra>",
        ))
    top = max([s[k] for s in summaries.values() for k in ("hourly", "hourly_adjusted")
               if pd.notna(s[k])], default=1)
    fig.update_xaxes(range=[0, top * 1.5], tickprefix="$",
                     title="Median starting rate ($/hr)")
    fig.update_yaxes(autorange="reversed")
    style_fig(fig, 420)
    fig.update_layout(barmode="group", showlegend=True, legend=dict(
        orientation="h", yanchor="bottom", y=1.01, x=0, traceorder="normal"))
    return fig


def region_table(data: pd.DataFrame) -> None:
    show = data.sort_values("name")[[
        "name", "location_label", "hourly_rate_min", "hourly_rate_col_adjusted",
        "monthly_rate_min", "sqft_min", "kitchen_monthly_cost_per_sqft",
    ]].rename(columns={
        "name": "Kitchen", "location_label": "Location",
        "hourly_rate_min": "Listed $/hr",
        "hourly_rate_col_adjusted": "Adjusted $/hr",
        "monthly_rate_min": "Starting $/mo", "sqft_min": "Sq ft",
        "kitchen_monthly_cost_per_sqft": "Rough $/sq ft/mo",
    })
    st.dataframe(
        show, hide_index=True, use_container_width=True,
        column_config={
            "Listed $/hr": st.column_config.NumberColumn(format="$%.2f"),
            "Adjusted $/hr": st.column_config.NumberColumn(format="$%.2f"),
            "Starting $/mo": st.column_config.NumberColumn(format="$%.0f"),
            "Sq ft": st.column_config.NumberColumn(format="%d"),
            "Rough $/sq ft/mo": st.column_config.NumberColumn(format="$%.2f"),
        },
    )
    st.caption(
        "'None' means the listing doesn't give that value. **Rough** cost per "
        "sq ft is the starting monthly rate divided by the listed sq ft, which is "
        "often the whole facility rather than the rented space, so it can badly "
        "understate the real cost."
    )


def regions_page() -> None:
    st.title("Regions & Cost")
    st.caption(
        f"Boston compared with four focus regions. Metro areas are everything within "
        f"{FOCUS_RADIUS_MILES} miles of downtown. "
        "Sidebar filters apply."
    )
    by_area = {area: filtered[filtered["focus_region"] == area] for area in FOCUS_AREAS}
    summaries = {area: region_summary(data) for area, data in by_area.items()}

    area = st.segmented_control(
        "Region", list(FOCUS_AREAS), default="Boston", format_func=FOCUS_AREAS.get,
        key="region_pick",
    ) or "Boston"
    region_detail(area, by_area[area], summaries[area])

    st.divider()
    st.subheader("All five regions side by side")
    st.table(comparison_table(summaries))
    st.caption(
        f"Figures based on fewer than {MIN_KITCHENS_FOR_STAT} kitchens show "
        f"\"Not listed\". Kitchen counts are in Sources & notes. Features and services are only counted "
        f"when a listing mentions them. {(filtered['focus_region'] == 'Other').sum()} "
        "matching kitchen(s) fall outside all five areas."
    )

    st.divider()
    st.header("Cost & Standard of Living")
    st.subheader("Commercial rent per sq ft")
    st.plotly_chart(rent_range_chart(area_costs), use_container_width=True)

    st.subheader("Cost of living")
    fig = area_bar(area_costs["cost_of_living_index"], lambda v: f"{v:.1f}",
                   "Regional Price Parity (US average = 100)")
    # labels at the base of each bar so the US-average line never crosses them
    fig.update_traces(textposition="inside", insidetextanchor="start")
    fig.add_vline(x=100, line=dict(color=GRAY, dash="dot", width=2),
                  annotation_text="US average", annotation_position="top")
    fig.update_layout(margin=dict(t=30))
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Hourly rates: listed vs. cost-of-living adjusted")
    st.plotly_chart(rate_comparison(summaries), use_container_width=True)

    st.subheader(f"Kitchen costs: {FOCUS_AREAS[area]}")
    if by_area[area].empty:
        if (df["focus_region"] == area).any():
            empty_state()
        else:
            st.info("No kitchens in the data yet.")
    else:
        region_table(by_area[area])

    sources_and_notes(summaries)


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------
nav = st.navigation([
    st.Page(map_page, title="Kitchen Map", icon=":material/map:", default=True),
    st.Page(insights_page, title="Insights & Compare", icon=":material/insights:",
            url_path="insights"),
    st.Page(regions_page, title="Regions & Cost", icon=":material/payments:",
            url_path="regions"),
])
nav.run()
