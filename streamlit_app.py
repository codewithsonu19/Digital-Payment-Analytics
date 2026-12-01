from __future__ import annotations

from pathlib import Path

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st

from phonepe_data import (
    METRICS,
    STATE_CENTROIDS,
    filter_rows,
    load_datasets,
    metric_breakdown,
    metric_by_state,
    metric_trend,
    yoy_change,
)


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data" / "raw"
DISTRICT_METRICS = [
    "District transaction count",
    "District transaction value (INR)",
    "District registered users",
    "Top district transaction count",
    "Top district transaction value (INR)",
    "Top district registered users",
]

st.set_page_config(
    page_title="PhonePe Pulse | India Digital Payments",
    page_icon="📱",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root { --pulse-purple: #6d28d9; }
    .stApp { background: #f7f5fb; }
    [data-testid="stSidebar"] { background: #f0ebf8; }
    .hero {
        padding: 1.6rem 1.8rem;
        border-radius: 18px;
        color: white;
        background: linear-gradient(115deg, #3b146b 0%, #6824a5 58%, #9b4de0 100%);
        margin-bottom: 1.2rem;
    }
    .hero h1 { margin: 0 0 .35rem 0; font-size: 2rem; }
    .hero p { margin: 0; color: #eee2ff; }
    [data-testid="stMetric"] {
        background: white;
        border: 1px solid #e8e1f1;
        border-radius: 14px;
        padding: .9rem 1rem;
    }
    .small-note { color: #655b70; font-size: .88rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner="Loading PhonePe Pulse CSV files...")
def get_datasets(data_directory: str) -> dict[str, pd.DataFrame]:
    return load_datasets(data_directory)


def compact_number(value: float, *, currency: bool = False) -> str:
    if pd.isna(value):
        return "—"
    prefix = "₹" if currency else ""
    absolute = abs(float(value))
    for divisor, suffix in ((10_000_000, "Cr"), (100_000, "L"), (1_000, "K")):
        if absolute >= divisor:
            return f"{prefix}{value / divisor:,.2f} {suffix}"
    return f"{prefix}{value:,.0f}" if not currency else f"{prefix}{value:,.2f}"


def metric_format(value: float, metric_name: str) -> str:
    kind = METRICS[metric_name]["kind"]
    if kind == "device_brand_share":
        return f"{value:.1%}"
    return compact_number(
        value,
        currency=kind in {
            "transaction_value",
            "average_ticket",
            "district_transaction_value",
            "top_transaction_value",
        },
    )


def selected_metric_total(
    datasets: dict[str, pd.DataFrame],
    metric_name: str,
    *,
    year: int,
    quarter: int | None,
    state: str | None,
    trans_type: str | None,
) -> float:
    frame = metric_by_state(
        datasets,
        metric_name,
        year=year,
        quarter=quarter,
        state=state,
        trans_type=trans_type,
    )
    return float(frame["metric_value"].sum())


def calculate_growth(
    datasets: dict[str, pd.DataFrame],
    metric_name: str,
    *,
    year: int,
    quarter: int | None,
    state: str | None,
    trans_type: str | None,
) -> float | None:
    available_years = set(
        datasets[METRICS[metric_name]["source"]]["year"].unique().tolist()
    )
    previous_year = year - 1
    if previous_year not in available_years:
        return None

    current = selected_metric_total(
        datasets,
        metric_name,
        year=year,
        quarter=quarter,
        state=state,
        trans_type=trans_type,
    )
    previous = selected_metric_total(
        datasets,
        metric_name,
        year=previous_year,
        quarter=quarter,
        state=state,
        trans_type=trans_type,
    )
    return yoy_change(current, previous)


def make_map(state_values: pd.DataFrame, metric_name: str) -> pdk.Deck | None:
    if state_values.empty:
        return None

    missing_coordinates = sorted(
        set(state_values["state"]) - set(STATE_CENTROIDS)
    )
    if missing_coordinates:
        raise ValueError(
            "No state-centroid coordinates are configured for: "
            + ", ".join(missing_coordinates)
        )

    view = state_values.copy()
    view["latitude"] = view["state"].map(
        lambda state_name: STATE_CENTROIDS[state_name][0]
    )
    view["longitude"] = view["state"].map(
        lambda state_name: STATE_CENTROIDS[state_name][1]
    )
    low = float(view["metric_value"].min())
    high = float(view["metric_value"].max())
    if high == low:
        view["normalized"] = 0.5
    else:
        view["normalized"] = (view["metric_value"] - low) / (high - low)
    view["radius_m"] = 14000 + view["normalized"].pow(0.5) * 52000
    view["color_r"] = (211 - view["normalized"] * 122).round().astype(int)
    view["color_g"] = (187 - view["normalized"] * 148).round().astype(int)
    view["color_b"] = (245 - view["normalized"] * 83).round().astype(int)
    view["value_label"] = view["metric_value"].map(
        lambda value: metric_format(value, metric_name)
    )

    layer = pdk.Layer(
        "ScatterplotLayer",
        data=view,
        get_position="[longitude, latitude]",
        get_radius="radius_m",
        get_fill_color="[color_r, color_g, color_b, 200]",
        get_line_color=[255, 255, 255, 220],
        line_width_min_pixels=1,
        pickable=True,
        auto_highlight=True,
        radius_min_pixels=6,
        radius_max_pixels=28,
    )
    return pdk.Deck(
        layers=[layer],
        initial_view_state=pdk.ViewState(
            latitude=22.5, longitude=82.5, zoom=3.25, pitch=0
        ),
        map_style="dark",
        tooltip={"text": "{state}\n{value_label}"},
    )


source_mode = st.sidebar.radio(
    "Data source",
    ["Supplied CSV snapshot", "Official PhonePe Pulse (live JSON)"],
    help=(
        "The official JSON mode uses the latest upstream data schema. "
        "It is kept separate from the older supplied CSV snapshot."
    ),
)
if source_mode == "Official PhonePe Pulse (live JSON)":
    from official_pulse import render_official_dashboard

    render_official_dashboard()
    st.stop()


try:
    datasets = get_datasets(str(DATA_DIR))
except (FileNotFoundError, ValueError) as error:
    st.error(f"Could not load the supplied PhonePe data: {error}")
    st.info("Place the six supplied CSV files in the project's `data/raw` folder.")
    st.stop()

years = sorted(
    datasets["aggregated_transaction"]["year"].unique().tolist(), reverse=True
)
states = sorted(datasets["aggregated_transaction"]["state"].unique().tolist())
transaction_types = sorted(
    datasets["aggregated_transaction"]["trans_type"].dropna().unique().tolist()
)
brands = sorted(datasets["aggregated_user"]["brand"].dropna().unique().tolist())

st.sidebar.title("Explore the data")
year_choice = st.sidebar.selectbox("Reporting year", ["All years", *years], index=1)
year_filter = None if year_choice == "All years" else int(year_choice)
quarter_choice = st.sidebar.selectbox(
    "Quarter", ["All quarters", "Q1", "Q2", "Q3", "Q4"]
)
quarter_filter = (
    None if quarter_choice == "All quarters" else int(quarter_choice[-1])
)
state_choice = st.sidebar.selectbox("State / union territory", ["All states", *states])
state_filter = None if state_choice == "All states" else state_choice
type_choice = st.sidebar.selectbox(
    "Transaction category", ["All categories", *transaction_types]
)
type_filter = None if type_choice == "All categories" else type_choice
brand_choice = st.sidebar.selectbox("Device brand", ["All brands", *brands])
brand_filter = None if brand_choice == "All brands" else brand_choice
st.sidebar.divider()
st.sidebar.caption(
    "Source: supplied PhonePe Pulse CSV snapshot. "
    "User-count records are reported measures, not deduplicated people."
)

st.markdown(
    """
    <div class="hero">
      <h1>PhonePe Pulse · India’s digital payments</h1>
      <p>Explore transaction activity, reported users, device mix, and district leaders.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

selected_metric = st.selectbox(
    "Explore an indicator",
    list(METRICS),
    help="12 indicators are available across the six supplied datasets.",
)
metric_kind = METRICS[selected_metric]["kind"]
period_label = (
    f"{year_choice}, {quarter_choice.lower()}"
    if year_choice != "All years"
    else "all available years"
)

if year_filter is None:
    comparison_year = max(years)
else:
    comparison_year = year_filter

current_transaction_count = selected_metric_total(
    datasets,
    "Transaction count",
    year=comparison_year,
    quarter=quarter_filter,
    state=state_filter,
    trans_type=type_filter,
)
current_transaction_value = selected_metric_total(
    datasets,
    "Transaction value (INR)",
    year=comparison_year,
    quarter=quarter_filter,
    state=state_filter,
    trans_type=type_filter,
)
current_registered_users = selected_metric_total(
    datasets,
    "Registered users",
    year=comparison_year,
    quarter=quarter_filter,
    state=state_filter,
    trans_type=None,
)
current_avg_ticket = (
    current_transaction_value / current_transaction_count
    if current_transaction_count
    else 0
)
transaction_growth = calculate_growth(
    datasets,
    "Transaction count",
    year=comparison_year,
    quarter=quarter_filter,
    state=state_filter,
    trans_type=type_filter,
)
registered_user_growth = calculate_growth(
    datasets,
    "Registered users",
    year=comparison_year,
    quarter=quarter_filter,
    state=state_filter,
    trans_type=None,
)

latest_period_note = (
    f"YoY compares {comparison_year} with {comparison_year - 1}; "
    + (
        f"Q{quarter_filter} against Q{quarter_filter}."
        if quarter_filter is not None
        else "full-year transactions and the latest-quarter user snapshot."
    )
)
kpi_columns = st.columns(4)
kpi_columns[0].metric(
    "Transactions",
    compact_number(current_transaction_count),
    delta=f"{transaction_growth:+.1f}% YoY" if transaction_growth is not None else "YoY unavailable",
)
kpi_columns[1].metric(
    "Transaction value",
    compact_number(current_transaction_value, currency=True),
)
kpi_columns[2].metric(
    "Registered users",
    compact_number(current_registered_users),
    delta=f"{registered_user_growth:+.1f}% YoY" if registered_user_growth is not None else "YoY unavailable",
)
kpi_columns[3].metric("Average ticket size", compact_number(current_avg_ticket, currency=True))
st.caption(latest_period_note)
st.caption(f"{len(METRICS)} indicators available · Active period: {period_label}.")

state_values = metric_by_state(
    datasets,
    selected_metric,
    year=year_filter,
    quarter=quarter_filter,
    state=state_filter,
    trans_type=type_filter,
    brand=brand_filter,
)
breakdown, _ = metric_breakdown(
    datasets,
    selected_metric,
    year=year_filter,
    quarter=quarter_filter,
    state=state_filter,
    trans_type=type_filter,
    brand=brand_filter,
)
trend = metric_trend(
    datasets,
    selected_metric,
    year=year_filter,
    state=state_filter,
    trans_type=type_filter,
    brand=brand_filter,
)

map_tab, trends_tab, explorer_tab, notes_tab = st.tabs(
    ["Geographic overview", "Trends & rankings", "Data explorer", "Notes & methodology"]
)

with map_tab:
    map_column, rank_column = st.columns([1.7, 1])
    with map_column:
        st.subheader(f"{selected_metric} by state")
        if state_filter is None:
            st.caption(
                f"State-level view for {period_label}. Circle size and shade indicate magnitude."
            )
        else:
            st.caption(
                f"Selected geography: {state_filter}. Use the sidebar to return to all states."
            )
        deck = make_map(state_values, selected_metric)
        if deck is None:
            st.info("No records match the current filters.")
        else:
            st.pydeck_chart(deck, width="stretch", height=510)
        st.caption(
            "Markers use approximate state centroids; the supplied files do not include "
            "state or district boundary geometry."
        )
    with rank_column:
        st.subheader("Top contributors")
        if breakdown.empty:
            st.info("No records match the current filters.")
        else:
            chart_data = breakdown.copy()
            chart_data["display_value"] = chart_data["metric_value"].map(
                lambda value: metric_format(value, selected_metric)
            )
            value_axis = alt.Axis(format=".0%") if metric_kind == "device_brand_share" else alt.Axis(format="~s")
            chart = (
                alt.Chart(chart_data)
                .mark_bar(color="#6d28d9", cornerRadiusEnd=5)
                .encode(
                    x=alt.X(
                        "metric_value:Q",
                        title=selected_metric,
                        axis=value_axis,
                    ),
                    y=alt.Y("contributor:N", sort="-x", title=None),
                    tooltip=[
                        alt.Tooltip("contributor:N", title="Contributor"),
                        alt.Tooltip("display_value:N", title=selected_metric),
                    ],
                )
                .properties(height=420)
            )
            st.altair_chart(chart, width="stretch")
            st.caption(
                "For device-brand indicators, reported brand counts can overlap and "
                "should not be interpreted as unique people."
            )

with trends_tab:
    st.subheader(f"Quarterly trend · {selected_metric}")
    if trend.empty:
        st.info("No time-series records match the current filters.")
    else:
        trend_chart = (
            alt.Chart(trend)
            .mark_line(color="#6d28d9", point=alt.OverlayMarkDef(color="#9b4de0"))
            .encode(
                x=alt.X("period:T", title="Quarter"),
                y=alt.Y("metric_value:Q", title=selected_metric, axis=alt.Axis(format="~s")),
                tooltip=[
                    alt.Tooltip("period:T", title="Quarter"),
                    alt.Tooltip("metric_value:Q", title=selected_metric, format=",.2f"),
                ],
            )
            .properties(height=330)
        )
        st.altair_chart(trend_chart, width="stretch")
    st.caption(
        "The trend shows each quarter in the selected year (or all years). "
        "The quarter filter applies to the map and KPIs, not this trend."
    )

    st.subheader("Selected-period takeaways")
    takeaways = []
    if not state_values.empty:
        leading_state = state_values.sort_values(
            "metric_value", ascending=False
        ).iloc[0]
        takeaways.append(
            f"- Highest state-level **{selected_metric.lower()}**: "
            f"**{leading_state['state']}** "
            f"({metric_format(leading_state['metric_value'], selected_metric)})."
        )
    if transaction_growth is not None:
        direction = "increased" if transaction_growth >= 0 else "decreased"
        takeaways.append(
            f"- Transaction count **{direction} {abs(transaction_growth):.1f}%** "
            f"year over year for the selected state/category filters."
        )
    if registered_user_growth is not None:
        direction = "increased" if registered_user_growth >= 0 else "decreased"
        takeaways.append(
            f"- Registered-user measure **{direction} "
            f"{abs(registered_user_growth):.1f}%** year over year, using the "
            "latest available quarter in each year."
        )
    if takeaways:
        st.markdown("\n".join(takeaways))
    else:
        st.info("Not enough prior-period data is available for a year-over-year takeaway.")

    if metric_kind in {"transaction_count", "transaction_value", "average_ticket"}:
        st.subheader("Payment category breakdown")
        category_data = filter_rows(
            datasets["aggregated_transaction"],
            year=year_filter,
            quarter=quarter_filter,
            state=state_filter,
            trans_type=type_filter,
        )
        category_value = "trans_counts" if metric_kind == "transaction_count" else "amount"
        category_data = category_data.groupby("trans_type", as_index=False).agg(
            amount=("amount", "sum"), trans_counts=("trans_counts", "sum")
        )
        if metric_kind == "average_ticket":
            category_data["metric_value"] = category_data["amount"].div(
                category_data["trans_counts"].replace(0, pd.NA)
            )
        else:
            category_data["metric_value"] = category_data[category_value]
        category_chart = (
            alt.Chart(category_data)
            .mark_bar(color="#8b5cf6", cornerRadiusEnd=5)
            .encode(
                x=alt.X("metric_value:Q", title=selected_metric, axis=alt.Axis(format="~s")),
                y=alt.Y("trans_type:N", sort="-x", title=None),
                tooltip=[
                    alt.Tooltip("trans_type:N", title="Category"),
                    alt.Tooltip("metric_value:Q", title=selected_metric, format=",.2f"),
                ],
            )
            .properties(height=260)
        )
        st.altair_chart(category_chart, width="stretch")

with explorer_tab:
    st.subheader("State-level indicator values")
    if state_values.empty:
        st.info("No records match the current filters.")
    else:
        display_values = state_values.copy()
        display_values["value"] = display_values["metric_value"].map(
            lambda value: metric_format(value, selected_metric)
        )
        display_values = display_values[["state", "value"]].sort_values(
            "state", ignore_index=True
        )
        st.dataframe(display_values, width="stretch", hide_index=True)
        st.download_button(
            "Download state-level CSV",
            data=state_values.to_csv(index=False).encode("utf-8"),
            file_name="phonepe_pulse_state_indicator.csv",
            mime="text/csv",
        )

    with st.expander("District drill-down and top-district rankings"):
        district_metric = st.selectbox(
            "District indicator",
            DISTRICT_METRICS,
            key="district_metric",
        )
        district_rows, _ = metric_breakdown(
            datasets,
            district_metric,
            year=year_filter,
            quarter=quarter_filter,
            state=state_filter,
        )
        if district_rows.empty:
            st.info("No district records match the current filters.")
        else:
            district_rows = district_rows.rename(
                columns={"contributor": "District / state", "metric_value": "Value"}
            )
            st.dataframe(district_rows, width="stretch", hide_index=True)
            st.download_button(
                "Download district ranking",
                data=district_rows.to_csv(index=False).encode("utf-8"),
                file_name="phonepe_pulse_district_ranking.csv",
                mime="text/csv",
                key="district_download",
            )

with notes_tab:
    st.subheader("Coverage and interpretation")
    inventory = []
    for dataset_name, frame in datasets.items():
        inventory.append(
            {
                "Dataset": dataset_name.replace("_", " ").title(),
                "Rows": len(frame),
                "Years": f"{frame['year'].min()}–{frame['year'].max()}",
                "States / UTs": frame["state"].nunique(),
            }
        )
    st.dataframe(pd.DataFrame(inventory), width="stretch", hide_index=True)

    st.markdown(
        """
        - All six CSVs are loaded locally from `data/raw`; this dashboard does not fetch
          continuously updated data from PhonePe.
        - State maps use approximate centroids because the supplied datasets contain no
          geographic coordinates or boundary files. Districts are available as ranked
          drill-downs, not as district polygons.
        - “Transaction value” is the reported value of payments, not PhonePe revenue.
        - User and device-brand measures follow the supplied dataset definitions.
          Device-brand counts are not deduplicated unique people.
        - When all quarters are selected, transaction metrics add the four quarters;
          user snapshots use the latest available quarter in the selected year.
        - The basemap may need an internet connection to load its map tiles.
        """
    )
