"""Loading, validating, and aggregating the supplied PhonePe Pulse CSV files."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


DATA_FILES = {
    "aggregated_transaction": "aggregated_transaction.csv",
    "aggregated_user": "aggregated_user.csv",
    "map_transaction": "map_transaction.csv",
    "map_user": "map_user.csv",
    "top_transaction": "top_transaction.csv",
    "top_user": "top_user.csv",
}

REQUIRED_COLUMNS = {
    "aggregated_transaction": {
        "states", "year", "quarter", "trans_type", "trans_counts", "amount"
    },
    "aggregated_user": {
        "states", "year", "quarter", "brand", "user_counts", "percentage"
    },
    "map_transaction": {
        "states", "year", "quarter", "district", "trans_counts", "amount"
    },
    "map_user": {
        "states", "year", "quarter", "district", "registered_user_counts"
    },
    "top_transaction": {
        "states", "year", "quarter", "district", "trans_counts", "amount"
    },
    "top_user": {
        "states", "year", "quarter", "district", "registered_user_counts"
    },
}

STATE_NAMES = {
    "andaman-&-nicobar-islands": "Andaman & Nicobar Islands",
    "andhra-pradesh": "Andhra Pradesh",
    "arunachal-pradesh": "Arunachal Pradesh",
    "assam": "Assam",
    "bihar": "Bihar",
    "chandigarh": "Chandigarh",
    "chhattisgarh": "Chhattisgarh",
    "dadra-&-nagar-haveli-&-daman-&-diu": "Dadra & Nagar Haveli and Daman & Diu",
    "delhi": "Delhi",
    "goa": "Goa",
    "gujarat": "Gujarat",
    "haryana": "Haryana",
    "himachal-pradesh": "Himachal Pradesh",
    "jammu-&-kashmir": "Jammu & Kashmir",
    "jharkhand": "Jharkhand",
    "karnataka": "Karnataka",
    "kerala": "Kerala",
    "ladakh": "Ladakh",
    "lakshadweep": "Lakshadweep",
    "madhya-pradesh": "Madhya Pradesh",
    "maharashtra": "Maharashtra",
    "manipur": "Manipur",
    "meghalaya": "Meghalaya",
    "mizoram": "Mizoram",
    "nagaland": "Nagaland",
    "odisha": "Odisha",
    "puducherry": "Puducherry",
    "punjab": "Punjab",
    "rajasthan": "Rajasthan",
    "sikkim": "Sikkim",
    "tamil-nadu": "Tamil Nadu",
    "telangana": "Telangana",
    "tripura": "Tripura",
    "uttar-pradesh": "Uttar Pradesh",
    "uttarakhand": "Uttarakhand",
    "west-bengal": "West Bengal",
}

STATE_CENTROIDS = {
    "Andaman & Nicobar Islands": (11.7401, 92.6586),
    "Andhra Pradesh": (15.9129, 79.7400),
    "Arunachal Pradesh": (28.2180, 94.7278),
    "Assam": (26.2006, 92.9376),
    "Bihar": (25.0961, 85.3131),
    "Chandigarh": (30.7333, 76.7794),
    "Chhattisgarh": (21.2787, 81.8661),
    "Dadra & Nagar Haveli and Daman & Diu": (20.1809, 73.0169),
    "Delhi": (28.7041, 77.1025),
    "Goa": (15.2993, 74.1240),
    "Gujarat": (22.2587, 71.1924),
    "Haryana": (29.0588, 76.0856),
    "Himachal Pradesh": (31.1048, 77.1734),
    "Jammu & Kashmir": (33.7782, 76.5762),
    "Jharkhand": (23.6102, 85.2799),
    "Karnataka": (15.3173, 75.7139),
    "Kerala": (10.8505, 76.2711),
    "Ladakh": (34.1526, 77.5771),
    "Lakshadweep": (10.5667, 72.6417),
    "Madhya Pradesh": (22.9734, 78.6569),
    "Maharashtra": (19.7515, 75.7139),
    "Manipur": (24.6637, 93.9063),
    "Meghalaya": (25.4670, 91.3662),
    "Mizoram": (23.1645, 92.9376),
    "Nagaland": (26.1584, 94.5624),
    "Odisha": (20.9517, 85.0985),
    "Puducherry": (11.9416, 79.8083),
    "Punjab": (31.1471, 75.3412),
    "Rajasthan": (27.0238, 74.2179),
    "Sikkim": (27.5330, 88.5122),
    "Tamil Nadu": (11.1271, 78.6569),
    "Telangana": (18.1124, 79.0193),
    "Tripura": (23.9408, 91.9882),
    "Uttar Pradesh": (26.8467, 80.9462),
    "Uttarakhand": (30.0668, 79.0193),
    "West Bengal": (22.9868, 87.8550),
}

METRICS = {
    "Transaction count": {
        "source": "aggregated_transaction",
        "value": "trans_counts",
        "kind": "transaction_count",
        "snapshot": False,
    },
    "Transaction value (INR)": {
        "source": "aggregated_transaction",
        "value": "amount",
        "kind": "transaction_value",
        "snapshot": False,
    },
    "Average ticket size (INR)": {
        "source": "aggregated_transaction",
        "value": "amount",
        "kind": "average_ticket",
        "snapshot": False,
    },
    "Registered users": {
        "source": "map_user",
        "value": "registered_user_counts",
        "kind": "registered_users",
        "snapshot": True,
    },
    "District transaction count": {
        "source": "map_transaction",
        "value": "trans_counts",
        "kind": "district_transaction_count",
        "snapshot": False,
    },
    "District transaction value (INR)": {
        "source": "map_transaction",
        "value": "amount",
        "kind": "district_transaction_value",
        "snapshot": False,
    },
    "District registered users": {
        "source": "map_user",
        "value": "registered_user_counts",
        "kind": "district_registered_users",
        "snapshot": True,
    },
    "Device brand users": {
        "source": "aggregated_user",
        "value": "user_counts",
        "kind": "device_brand_users",
        "snapshot": True,
    },
    "Leading device brand share (%)": {
        "source": "aggregated_user",
        "value": "user_counts",
        "kind": "device_brand_share",
        "snapshot": True,
    },
    "Top district transaction count": {
        "source": "top_transaction",
        "value": "trans_counts",
        "kind": "top_transaction_count",
        "snapshot": False,
    },
    "Top district transaction value (INR)": {
        "source": "top_transaction",
        "value": "amount",
        "kind": "top_transaction_value",
        "snapshot": False,
    },
    "Top district registered users": {
        "source": "top_user",
        "value": "registered_user_counts",
        "kind": "top_registered_users",
        "snapshot": True,
    },
}

NUMERIC_COLUMNS = {
    "aggregated_transaction": ("year", "quarter", "trans_counts", "amount"),
    "aggregated_user": ("year", "quarter", "user_counts", "percentage"),
    "map_transaction": ("year", "quarter", "trans_counts", "amount"),
    "map_user": ("year", "quarter", "registered_user_counts"),
    "top_transaction": ("year", "quarter", "trans_counts", "amount"),
    "top_user": ("year", "quarter", "registered_user_counts"),
}


def _display_location(value: str) -> str:
    slug = str(value).strip().lower()
    if slug in STATE_NAMES:
        return STATE_NAMES[slug]
    return slug.replace("-", " ").replace("&", "&").title()


def load_datasets(data_dir: str | Path) -> dict[str, pd.DataFrame]:
    """Read all six input files and fail clearly if a file/schema is invalid."""
    root = Path(data_dir)
    datasets: dict[str, pd.DataFrame] = {}
    for key, filename in DATA_FILES.items():
        path = root / filename
        if not path.is_file():
            raise FileNotFoundError(f"Required PhonePe dataset is missing: {path}")

        frame = pd.read_csv(path)
        frame = frame.loc[:, ~frame.columns.astype(str).str.startswith("Unnamed:")]
        missing = REQUIRED_COLUMNS[key] - set(frame.columns)
        if missing:
            raise ValueError(
                f"{filename} is missing required columns: {', '.join(sorted(missing))}"
            )

        for column in NUMERIC_COLUMNS[key]:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
            if frame[column].isna().any():
                raise ValueError(f"{filename} contains invalid values in '{column}'.")

        frame["year"] = frame["year"].astype(int)
        frame["quarter"] = frame["quarter"].astype(int)
        if not frame["quarter"].between(1, 4).all():
            raise ValueError(f"{filename} contains a quarter outside 1–4.")

        frame["state_slug"] = frame["states"].astype(str).str.strip().str.lower()
        frame["state"] = frame["state_slug"].map(_display_location)
        for column in ("district", "brand", "trans_type"):
            if column in frame.columns:
                frame[column] = (
                    frame[column]
                    .astype("string")
                    .str.strip()
                    .str.replace("-", " ", regex=False)
                    .str.title()
                )
        datasets[key] = frame

    return datasets


def filter_rows(
    frame: pd.DataFrame,
    *,
    year: int | None = None,
    quarter: int | None = None,
    state: str | None = None,
    trans_type: str | None = None,
    brand: str | None = None,
    snapshot: bool = False,
) -> pd.DataFrame:
    """Apply the dashboard filters; for snapshots, use the latest available period."""
    result = frame
    if year is None and snapshot:
        year = int(result["year"].max())
    if year is not None:
        result = result[result["year"] == year]
    if quarter is None and snapshot and not result.empty:
        quarter = int(result["quarter"].max())
    if quarter is not None:
        result = result[result["quarter"] == quarter]
    if state is not None and "state" in result.columns:
        result = result[result["state"] == state]
    if trans_type is not None and trans_type != "All" and "trans_type" in result:
        result = result[result["trans_type"] == trans_type]
    if brand is not None and brand != "All" and "brand" in result:
        result = result[result["brand"] == brand]
    return result


def metric_by_state(
    datasets: dict[str, pd.DataFrame],
    metric_name: str,
    *,
    year: int | None = None,
    quarter: int | None = None,
    state: str | None = None,
    trans_type: str | None = None,
    brand: str | None = None,
) -> pd.DataFrame:
    """Aggregate one selected indicator to state-level values for the map."""
    metric = METRICS[metric_name]
    source = datasets[metric["source"]]
    frame = filter_rows(
        source,
        year=year,
        quarter=quarter,
        state=state,
        trans_type=trans_type,
        brand=brand,
        snapshot=bool(metric["snapshot"]),
    )
    kind = metric["kind"]

    if kind == "average_ticket":
        result = frame.groupby("state", as_index=False).agg(
            amount=("amount", "sum"), trans_counts=("trans_counts", "sum")
        )
        result["metric_value"] = result["amount"].div(
            result["trans_counts"].replace(0, pd.NA)
        )
        return result[["state", "metric_value"]].dropna()

    if kind == "device_brand_share":
        all_brands = filter_rows(
            source,
            year=year,
            quarter=quarter,
            state=state,
            snapshot=True,
        )
        counts = all_brands.groupby(["state", "brand"], as_index=False)[
            "user_counts"
        ].sum()
        counts["share"] = counts["user_counts"].div(
            counts.groupby("state")["user_counts"].transform("sum").replace(0, pd.NA)
        )
        if brand is not None and brand != "All":
            counts = counts[counts["brand"] == brand]
        else:
            counts = counts.loc[counts.groupby("state")["share"].idxmax()]
        return counts[["state", "share"]].rename(
            columns={"share": "metric_value"}
        ).dropna()

    return (
        frame.groupby("state", as_index=False)[metric["value"]]
        .sum()
        .rename(columns={metric["value"]: "metric_value"})
    )


def metric_breakdown(
    datasets: dict[str, pd.DataFrame],
    metric_name: str,
    *,
    year: int | None = None,
    quarter: int | None = None,
    state: str | None = None,
    trans_type: str | None = None,
    brand: str | None = None,
) -> tuple[pd.DataFrame, str]:
    """Return a ranked breakdown appropriate to the selected indicator."""
    metric = METRICS[metric_name]
    source = datasets[metric["source"]]
    frame = filter_rows(
        source,
        year=year,
        quarter=quarter,
        state=state,
        trans_type=trans_type,
        brand=brand,
        snapshot=bool(metric["snapshot"]),
    )
    kind = metric["kind"]

    if kind == "average_ticket":
        grouped = frame.groupby("state", as_index=False).agg(
            amount=("amount", "sum"), trans_counts=("trans_counts", "sum")
        )
        grouped["metric_value"] = grouped["amount"].div(
            grouped["trans_counts"].replace(0, pd.NA)
        )
        grouped["contributor"] = grouped["state"]
    elif kind == "device_brand_share":
        frame = filter_rows(
            source, year=year, quarter=quarter, state=state, snapshot=True
        )
        grouped = frame.groupby("brand", as_index=False)["user_counts"].sum()
        grouped["metric_value"] = grouped["user_counts"].div(
            grouped["user_counts"].sum()
        )
        if brand is not None and brand != "All":
            grouped = grouped[grouped["brand"] == brand]
        grouped["contributor"] = grouped["brand"]
    elif "district" in frame.columns:
        grouped = frame.groupby(["state", "district"], as_index=False)[
            metric["value"]
        ].sum()
        grouped["contributor"] = grouped["district"] + " · " + grouped["state"]
        grouped = grouped.rename(columns={metric["value"]: "metric_value"})
    elif "brand" in frame.columns:
        grouped = frame.groupby("brand", as_index=False)[metric["value"]].sum()
        grouped["contributor"] = grouped["brand"]
        grouped = grouped.rename(columns={metric["value"]: "metric_value"})
    else:
        grouped = frame.groupby("state", as_index=False)[metric["value"]].sum()
        grouped["contributor"] = grouped["state"]
        grouped = grouped.rename(columns={metric["value"]: "metric_value"})

    if "metric_value" not in grouped.columns:
        grouped = grouped.rename(columns={metric["value"]: "metric_value"})
    grouped = grouped.dropna(subset=["metric_value"])
    grouped = grouped.sort_values("metric_value", ascending=False).head(10)
    return grouped[["contributor", "metric_value"]], metric_name


def metric_trend(
    datasets: dict[str, pd.DataFrame],
    metric_name: str,
    *,
    year: int | None = None,
    state: str | None = None,
    trans_type: str | None = None,
    brand: str | None = None,
) -> pd.DataFrame:
    """Build a quarterly time series while preserving the snapshot meaning of users."""
    metric = METRICS[metric_name]
    frame = filter_rows(
        datasets[metric["source"]],
        year=year,
        state=state,
        trans_type=trans_type,
        brand=brand,
    )
    kind = metric["kind"]

    if kind == "average_ticket":
        result = frame.groupby(["year", "quarter"], as_index=False).agg(
            amount=("amount", "sum"), trans_counts=("trans_counts", "sum")
        )
        result["metric_value"] = result["amount"].div(
            result["trans_counts"].replace(0, pd.NA)
        )
    elif kind == "device_brand_share":
        frame = filter_rows(
            datasets["aggregated_user"],
            year=year,
            state=state,
            snapshot=False,
        )
        grouped = frame.groupby(["year", "quarter", "brand"], as_index=False)[
            "user_counts"
        ].sum()
        grouped["share"] = grouped["user_counts"].div(
            grouped.groupby(["year", "quarter"])["user_counts"].transform("sum")
        )
        if brand is not None and brand != "All":
            grouped = grouped[grouped["brand"] == brand]
            result = grouped.groupby(["year", "quarter"], as_index=False)[
                "share"
            ].first()
        else:
            result = grouped.groupby(["year", "quarter"], as_index=False)[
                "share"
            ].max()
        result = result.rename(columns={"share": "metric_value"})
    else:
        if kind in {"registered_users", "district_registered_users", "top_registered_users", "device_brand_users"}:
            frame = frame.loc[frame.groupby("year")["quarter"].transform("max").eq(frame["quarter"])]
        result = frame.groupby(["year", "quarter"], as_index=False)[
            metric["value"]
        ].sum()
        result = result.rename(columns={metric["value"]: "metric_value"})

    result["period"] = pd.to_datetime(
        result["year"].astype(str)
        + "-"
        + (((result["quarter"] - 1) * 3) + 1).astype(str).str.zfill(2)
        + "-01"
    )
    return result.sort_values("period")[["period", "metric_value"]]


def yoy_change(current: float, previous: float) -> float | None:
    """Return percent change, or None when a meaningful baseline is unavailable."""
    if previous == 0 or pd.isna(previous):
        return None
    return (current - previous) / abs(previous) * 100
