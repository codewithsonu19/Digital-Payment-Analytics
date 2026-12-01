"""Read and visualize PhonePe's official Pulse JSON data repository."""

from __future__ import annotations

import json
import io
import math
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st

from phonepe_data import STATE_CENTROIDS, STATE_NAMES


RAW_DATA_URL = "https://raw.githubusercontent.com/PhonePe/pulse/main/data"
OFFICIAL_REPO_URL = "https://github.com/PhonePe/pulse"
LICENSE_URL = "https://github.com/PhonePe/pulse/blob/main/LICENSE"
LICENSE_PATH = Path(__file__).resolve().parent / "docs" / "CDLA-Permissive-2.0.txt"
FIRST_YEAR = 2018
CACHE_SECONDS = 6 * 60 * 60

INDICATOR_COLUMNS = {
    "Transaction count": ("transaction_count", False),
    "Transaction value (INR)": ("transaction_value_inr", True),
    "Registered users": ("registered_users", False),
    "Registered merchants": ("registered_merchants", False),
}


def _data_path(section: str, metric: str, year: int, quarter: int) -> str:
    if section == "aggregated":
        return f"aggregated/{metric}/country/india/{year}/{quarter}.json"
    if section == "map":
        return f"map/{metric}/hover/country/india/{year}/{quarter}.json"
    if section == "top":
        return f"top/{metric}/country/india/{year}/{quarter}.json"
    raise ValueError(f"Unsupported PhonePe Pulse data section: {section}")


def _request_json(path: str) -> dict:
    url = f"{RAW_DATA_URL}/{path}"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "PhonePe-Pulse-Analytics/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise FileNotFoundError(f"PhonePe Pulse period is not published: {path}") from error
        raise RuntimeError(
            f"PhonePe Pulse data request failed with HTTP {error.code}."
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(
            f"Could not reach the PhonePe Pulse repository: {error.reason}"
        ) from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"PhonePe Pulse returned invalid JSON for {path}.") from error

    if not isinstance(result, dict):
        raise ValueError(f"PhonePe Pulse returned an unexpected JSON shape for {path}.")
    return result


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def fetch_json(path: str) -> dict:
    """Fetch one public JSON file and cache the response."""
    return _request_json(path)


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def discover_latest_period() -> tuple[int, int]:
    """Find the newest published quarter using the transaction map as the index."""
    current_year = datetime.now().year
    for year in range(current_year, FIRST_YEAR - 1, -1):
        for quarter in (4, 3, 2, 1):
            path = _data_path("map", "transaction", year, quarter)
            try:
                fetch_json(path)
            except FileNotFoundError:
                continue
            return year, quarter
    raise FileNotFoundError("No PhonePe Pulse data was found from 2018 onward.")


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def load_period_payloads(year: int, quarter: int) -> dict[str, dict]:
    """Fetch all official aggregate, map, and top files for one period in parallel."""
    paths = {
        "aggregate_transaction": _data_path("aggregated", "transaction", year, quarter),
        "aggregate_user": _data_path("aggregated", "user", year, quarter),
        "aggregate_merchant": _data_path("aggregated", "merchant", year, quarter),
        "map_transaction": _data_path("map", "transaction", year, quarter),
        "map_user": _data_path("map", "user", year, quarter),
        "map_merchant": _data_path("map", "merchant", year, quarter),
        "top_transaction": _data_path("top", "transaction", year, quarter),
        "top_user": _data_path("top", "user", year, quarter),
        "top_merchant": _data_path("top", "merchant", year, quarter),
    }
    with ThreadPoolExecutor(max_workers=len(paths)) as executor:
        futures = {
            key: executor.submit(_request_json, path) for key, path in paths.items()
        }
        return {key: future.result() for key, future in futures.items()}


def _required(mapping: dict, key: str, source: str):
    if key not in mapping:
        raise ValueError(f"PhonePe Pulse {source} is missing '{key}'.")
    return mapping[key]


def _number(value, source: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"PhonePe Pulse {source} contains a non-numeric value.") from error
    if not math.isfinite(result):
        raise ValueError(f"PhonePe Pulse {source} contains a non-finite value.")
    return result


def _display_state(value: str) -> str:
    slug = str(value).strip().lower().replace(" ", "-")
    return STATE_NAMES.get(slug, str(value).strip().title())


def _total_metric(metric_list: list, source: str) -> dict:
    if not isinstance(metric_list, list):
        raise ValueError(f"PhonePe Pulse {source} has an invalid metric list.")
    for metric in metric_list:
        if metric.get("type") == "TOTAL":
            return metric
    raise ValueError(f"PhonePe Pulse {source} has no TOTAL metric.")


def parse_transaction_map(payload: dict) -> pd.DataFrame:
    data = _required(payload, "data", "transaction map")
    rows = _required(data, "hoverDataList", "transaction map")
    parsed = []
    seen_states = set()
    for row in rows:
        state = _display_state(_required(row, "name", "transaction map"))
        if state in seen_states:
            raise ValueError(f"PhonePe Pulse transaction map repeats state '{state}'.")
        seen_states.add(state)
        total = _total_metric(_required(row, "metric", "transaction map"), state)
        parsed.append(
            {
                "state": state,
                "transaction_count": _number(
                    _required(total, "count", state), state
                ),
                "transaction_value_inr": _number(
                    _required(total, "amount", state), state
                ),
            }
        )
    if not parsed:
        raise ValueError("PhonePe Pulse transaction map contains no state records.")
    return pd.DataFrame(parsed)


def parse_registration_map(payload: dict, metric_name: str) -> pd.DataFrame:
    data = _required(payload, "data", f"{metric_name} map")
    hover_data = _required(data, "hoverData", f"{metric_name} map")
    if not isinstance(hover_data, dict) or not hover_data:
        raise ValueError(f"PhonePe Pulse {metric_name} map contains no state records.")

    seen_states = set()
    rows = []
    column = f"registered_{metric_name}"
    for state_name, values in hover_data.items():
        state = _display_state(state_name)
        if state in seen_states:
            raise ValueError(f"PhonePe Pulse {metric_name} map repeats state '{state}'.")
        seen_states.add(state)
        rows.append(
            {
                "state": state,
                column: _number(
                    _required(values, "registeredCount", state), state
                ),
            }
        )
    return pd.DataFrame(rows)


def parse_country_registration(payload: dict, metric_name: str) -> float:
    data = _required(payload, "data", f"aggregated {metric_name}")
    aggregate = _required(data, "aggregated", f"aggregated {metric_name}")
    return _number(
        _required(aggregate, "registeredCount", metric_name), metric_name
    )


def parse_transaction_categories(payload: dict) -> pd.DataFrame:
    data = _required(payload, "data", "aggregated transactions")
    transaction_data = _required(data, "transactionData", "aggregated transactions")
    rows = []
    for item in transaction_data:
        instruments = _required(item, "paymentInstruments", "transaction category")
        total = _total_metric(instruments, "transaction category")
        rows.append(
            {
                "category": str(_required(item, "name", "transaction category")),
                "transaction_count": _number(
                    _required(total, "count", "transaction category"),
                    "transaction category",
                ),
            }
        )
    if not rows:
        raise ValueError("PhonePe Pulse contains no transaction categories.")
    return pd.DataFrame(rows).sort_values("transaction_count", ascending=False)


def parse_top_rows(payload: dict, *, metric: str, dimension: str) -> pd.DataFrame:
    data = _required(payload, "data", f"top {metric}")
    rows = _required(data, dimension, f"top {metric}")
    parsed = []
    for row in rows:
        if metric == "transaction":
            name = _required(row, "entityName", f"top {metric}")
            value = _required(
                _total_metric([_required(row, "metric", f"top {metric}")], metric),
                "count",
                metric,
            )
        else:
            name = _required(row, "name", f"top {metric}")
            value = _required(row, "registeredCount", metric)
        parsed.append(
            {
                "name": _display_state(name) if dimension == "states" else str(name).title(),
                "value": _number(value, f"top {metric}"),
            }
        )
    if not parsed:
        raise ValueError(f"PhonePe Pulse top {metric} data has no {dimension}.")
    return pd.DataFrame(parsed).sort_values("value", ascending=False)


def normalize_period(payloads: dict[str, dict]) -> dict[str, object]:
    """Convert the official JSON schema into dashboard-ready records."""
    transactions = parse_transaction_map(payloads["map_transaction"])
    users = parse_registration_map(payloads["map_user"], "users")
    merchants = parse_registration_map(payloads["map_merchant"], "merchants")

    states = transactions.merge(
        users, on="state", how="outer", validate="one_to_one"
    ).merge(
        merchants, on="state", how="outer", validate="one_to_one"
    )
    return {
        "states": states,
        "categories": parse_transaction_categories(payloads["aggregate_transaction"]),
        "registered_users": parse_country_registration(
            payloads["aggregate_user"], "users"
        ),
        "registered_merchants": parse_country_registration(
            payloads["aggregate_merchant"], "merchants"
        ),
        "top_transaction_states": parse_top_rows(
            payloads["top_transaction"], metric="transaction", dimension="states"
        ),
        "top_transaction_districts": parse_top_rows(
            payloads["top_transaction"], metric="transaction", dimension="districts"
        ),
        "top_user_states": parse_top_rows(
            payloads["top_user"], metric="user", dimension="states"
        ),
        "top_user_districts": parse_top_rows(
            payloads["top_user"], metric="user", dimension="districts"
        ),
        "top_merchant_states": parse_top_rows(
            payloads["top_merchant"], metric="merchant", dimension="states"
        ),
        "top_merchant_districts": parse_top_rows(
            payloads["top_merchant"], metric="merchant", dimension="districts"
        ),
    }


def _format_number(value: float, *, currency: bool = False) -> str:
    prefix = "₹" if currency else ""
    for divisor, suffix in ((10_000_000, "Cr"), (100_000, "L"), (1_000, "K")):
        if abs(value) >= divisor:
            return f"{prefix}{value / divisor:,.2f} {suffix}"
    return f"{prefix}{value:,.2f}" if currency else f"{value:,.0f}"


def _growth(current: float, previous: float | None) -> str | None:
    if previous is None or previous == 0:
        return None
    return f"{(current - previous) / abs(previous) * 100:+.1f}% YoY"


def _make_map(state_values: pd.DataFrame, column: str, *, currency: bool) -> pdk.Deck:
    missing = sorted(set(state_values["state"]) - set(STATE_CENTROIDS))
    if missing:
        raise ValueError(
            "No map coordinates are configured for: " + ", ".join(missing)
        )

    view = state_values.copy()
    view["latitude"] = view["state"].map(
        lambda state: STATE_CENTROIDS[state][0]
    )
    view["longitude"] = view["state"].map(
        lambda state: STATE_CENTROIDS[state][1]
    )
    minimum = float(view[column].min())
    maximum = float(view[column].max())
    view["normalized"] = (
        0.5
        if maximum == minimum
        else (view[column] - minimum) / (maximum - minimum)
    )
    view["radius_m"] = 14000 + view["normalized"].pow(0.5) * 52000
    view["color_r"] = (176 - view["normalized"] * 160).round().astype(int)
    view["color_g"] = (232 - view["normalized"] * 111).round().astype(int)
    view["color_b"] = (224 - view["normalized"] * 102).round().astype(int)
    view["value_label"] = view[column].map(
        lambda value: _format_number(value, currency=currency)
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


def _bar_chart(
    frame: pd.DataFrame,
    *,
    name_column: str,
    value_column: str,
    title: str,
    currency: bool = False,
    height: int = 280,
) -> alt.Chart:
    frame = frame.copy()
    display_column = "formatted_value"
    frame[display_column] = frame[value_column].map(
        lambda value: _format_number(value, currency=currency)
    )
    return (
        alt.Chart(frame)
        .mark_bar(color="#117c8a", cornerRadiusEnd=5)
        .encode(
            x=alt.X(
                f"{value_column}:Q",
                title=title,
                axis=alt.Axis(format="~s"),
            ),
            y=alt.Y(f"{name_column}:N", sort="-x", title=None),
            tooltip=[
                alt.Tooltip(f"{name_column}:N", title="Name"),
                alt.Tooltip(
                    f"{display_column}:N", title=title
                ),
            ],
        )
        .properties(height=height)
    )


def render_official_dashboard() -> None:
    """Render a dashboard for the current upstream PhonePe Pulse JSON schema."""
    st.markdown(
        """
        <div class="hero">
          <h1>India Digital Payments Explorer</h1>
          <p>Official PhonePe Pulse data · transactions, users, and merchants by quarter.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        with st.spinner("Checking the latest published PhonePe Pulse quarter..."):
            latest_year, latest_quarter = discover_latest_period()
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        st.error(f"Could not discover official PhonePe Pulse data: {error}")
        return

    years = list(range(latest_year, FIRST_YEAR - 1, -1))
    st.sidebar.title("Official data source")
    selected_year = st.sidebar.selectbox(
        "Reporting year", years, index=0, key="official_year"
    )
    latest_for_year = selected_year == latest_year
    quarters = list(range(1, latest_quarter + 1)) if latest_for_year else [1, 2, 3, 4]
    selected_quarter = st.sidebar.selectbox(
        "Quarter",
        quarters,
        index=len(quarters) - 1 if latest_for_year else 3,
        format_func=lambda value: f"Q{value}",
        key="official_quarter",
    )

    try:
        with st.spinner(
            f"Loading PhonePe Pulse data for Q{selected_quarter} {selected_year}..."
        ):
            current = normalize_period(
                load_period_payloads(selected_year, selected_quarter)
            )
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        st.error(f"Could not load the selected official data period: {error}")
        return

    previous = None
    if selected_year > FIRST_YEAR:
        try:
            with st.spinner("Loading the matching prior-year period for comparison..."):
                previous = normalize_period(
                    load_period_payloads(selected_year - 1, selected_quarter)
                )
        except FileNotFoundError:
            st.info("A matching prior-year quarter is not available for comparison.")
        except (RuntimeError, ValueError) as error:
            st.error(f"Could not load the prior-year comparison period: {error}")
            return

    state_options = sorted(current["states"]["state"].tolist())
    selected_state = st.sidebar.selectbox(
        "State / union territory",
        ["All states", *state_options],
        key="official_state",
    )
    state_filter = None if selected_state == "All states" else selected_state
    selected_indicator = st.sidebar.selectbox(
        "Map indicator",
        list(INDICATOR_COLUMNS),
        key="official_indicator",
    )
    metric_column, currency = INDICATOR_COLUMNS[selected_indicator]

    transaction_count = float(current["states"]["transaction_count"].sum())
    transaction_value = float(current["states"]["transaction_value_inr"].sum())
    registered_users = float(current["registered_users"])
    registered_merchants = float(current["registered_merchants"])
    prior_transaction_count = (
        float(previous["states"]["transaction_count"].sum())
        if previous is not None
        else None
    )
    prior_transaction_value = (
        float(previous["states"]["transaction_value_inr"].sum())
        if previous is not None
        else None
    )
    prior_users = float(previous["registered_users"]) if previous is not None else None
    prior_merchants = (
        float(previous["registered_merchants"]) if previous is not None else None
    )

    st.caption(
        f"Official repository snapshot: Q{selected_quarter} {selected_year}. "
        "Official JSON responses are cached locally for up to six hours."
    )
    kpis = st.columns(4)
    kpis[0].metric(
        "Transactions",
        _format_number(transaction_count),
        delta=_growth(transaction_count, prior_transaction_count),
    )
    kpis[1].metric(
        "Transaction value",
        _format_number(transaction_value, currency=True),
        delta=_growth(transaction_value, prior_transaction_value),
    )
    kpis[2].metric(
        "Registered users",
        _format_number(registered_users),
        delta=_growth(registered_users, prior_users),
    )
    kpis[3].metric(
        "Registered merchants",
        _format_number(registered_merchants),
        delta=_growth(registered_merchants, prior_merchants),
    )
    st.caption(
        "YoY values compare the same quarter in the prior year. "
        "The source's historical data has been restated; do not join it to the "
        "older supplied CSV series."
    )

    tabs = st.tabs(["Map & rankings", "Payment categories", "Source & definitions"])
    with tabs[0]:
        map_column, ranking_column = st.columns([1.6, 1])
        selected_values = current["states"]
        if state_filter is not None:
            selected_values = selected_values[
                selected_values["state"] == state_filter
            ]
        selected_values = selected_values.dropna(subset=[metric_column])
        with map_column:
            st.subheader(f"{selected_indicator} by state")
            if selected_values.empty:
                st.info("The selected state and measure have no data for this quarter.")
            else:
                deck = _make_map(
                    selected_values[["state", metric_column]],
                    metric_column,
                    currency=currency,
                )
                st.pydeck_chart(deck, width="stretch", height=510)
            st.caption(
                f"{len(selected_values)} states have data for this indicator. "
                "Markers use approximate state centroids; the official JSON "
                "contains state/district values but no boundary geometry."
            )

        with ranking_column:
            st.subheader("Top states")
            if metric_column == "transaction_count":
                state_ranking = current["top_transaction_states"]
                ranking_currency = False
            elif metric_column == "transaction_value_inr":
                state_ranking = (
                    current["states"][["state", metric_column]]
                    .sort_values(metric_column, ascending=False)
                    .head(10)
                    .rename(columns={"state": "name", metric_column: "value"})
                )
                ranking_currency = True
            elif metric_column == "registered_users":
                state_ranking = current["top_user_states"]
                ranking_currency = False
            else:
                state_ranking = current["top_merchant_states"]
                ranking_currency = False
            state_chart = _bar_chart(
                state_ranking.head(10),
                name_column="name",
                value_column="value",
                title=selected_indicator,
                currency=ranking_currency,
                height=300,
            )
            st.altair_chart(state_chart, width="stretch")
            st.caption("State ranking is nationwide, regardless of the map filter.")

            if metric_column in {"transaction_count", "transaction_value_inr"}:
                districts = current["top_transaction_districts"]
                district_title = (
                    "Transaction count"
                    if metric_column == "transaction_count"
                    else "Transaction count (Pulse top-district measure)"
                )
            elif metric_column == "registered_users":
                districts = current["top_user_districts"]
                district_title = "Registered users"
            else:
                districts = current["top_merchant_districts"]
                district_title = "Registered merchants"
            st.subheader("Top districts")
            district_chart = _bar_chart(
                districts.head(10),
                name_column="name",
                value_column="value",
                title=district_title,
                height=300,
            )
            st.altair_chart(district_chart, width="stretch")
            if metric_column == "transaction_value_inr":
                st.caption(
                    "PhonePe's top-district transaction file ranks districts by "
                    "transaction count, not transaction value."
                )

        export = io.BytesIO()
        with zipfile.ZipFile(export, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "state_metrics.csv", current["states"].to_csv(index=False)
            )
            archive.writestr(
                "CDLA-Permissive-2.0.txt",
                LICENSE_PATH.read_text(encoding="utf-8"),
            )
        st.download_button(
            "Download state metrics + data license",
            data=export.getvalue(),
            file_name=f"phonepe_pulse_official_{selected_year}_Q{selected_quarter}.zip",
            mime="application/zip",
        )

    with tabs[1]:
        st.subheader(f"Transaction categories · Q{selected_quarter} {selected_year}")
        category_chart = _bar_chart(
            current["categories"].rename(columns={"category": "name"}),
            name_column="name",
            value_column="transaction_count",
            title="Transactions",
            height=320,
        )
        st.altair_chart(category_chart, width="stretch")
        st.dataframe(
            current["categories"].rename(
                columns={
                    "category": "Category",
                    "transaction_count": "Transaction count",
                }
            ),
            width="stretch",
            hide_index=True,
        )
        st.caption(
            "Categories are taken directly from the selected quarter's official "
            "JSON response; labels can differ from the older CSV snapshot."
        )

    with tabs[2]:
        st.markdown(
            f"""
            - **Data repository:** [PhonePe Pulse]({OFFICIAL_REPO_URL})
            - **Data license:** [CDLA-Permissive-2.0]({LICENSE_URL})
            - **Coverage:** Q1 2018 through the latest quarter discovered in the
              official repository.
            - **Refresh:** latest JSON is fetched from the repository and cached
              for up to six hours; network access is required.
            - **Registered merchants:** the source reports registered merchants
              as a life-to-date measure.
            - **Historical comparisons:** the official repository restates prior
              periods; its updated series must not be joined to the older supplied
              CSV series.
            - **Geography:** source files do not contain boundary geometry, so
              map markers use approximate state centroids.
            """
        )
