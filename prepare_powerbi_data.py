"""Prepare a single, typed fact table for the native Power BI report."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from phonepe_data import load_datasets


ROOT = Path(__file__).resolve().parent
INPUT_DIR = ROOT / "data" / "raw"
OUTPUT_FILE = ROOT / "data" / "powerbi" / "phonepe_facts.csv"

FACT_COLUMNS = [
    "Indicator",
    "Year",
    "Quarter",
    "State",
    "MapState",
    "StateSlug",
    "District",
    "Category",
    "Brand",
    "Value",
    "Numerator",
    "Denominator",
    "Unit",
    "MeasureType",
]

MAP_STATE_NAMES = {
    "Andaman & Nicobar Islands": "Andaman & Nicobar",
    "Dadra & Nagar Haveli and Daman & Diu": (
        "Dadra and Nagar Haveli and Daman and Diu"
    ),
}


def prepare_powerbi_data(
    input_dir: str | Path = INPUT_DIR,
    output_file: str | Path = OUTPUT_FILE,
) -> int:
    """Write validated supplied data in a long format suitable for Power BI."""
    datasets = load_datasets(input_dir)
    facts: list[dict[str, object]] = []

    def append_rows(
        frame: pd.DataFrame,
        *,
        indicator: str,
        value_column: str,
        unit: str,
        measure_type: str,
        category_column: str | None = None,
        brand_column: str | None = None,
        district_column: str | None = None,
        numerator_column: str | None = None,
        denominator_column: str | None = None,
        value_multiplier: float = 1,
    ) -> None:
        for row in frame.to_dict("records"):
            facts.append(
                {
                    "Indicator": indicator,
                    "Year": int(row["year"]),
                    "Quarter": int(row["quarter"]),
                    "State": row["state"],
                    "MapState": MAP_STATE_NAMES.get(row["state"], row["state"]),
                    "StateSlug": row["state_slug"],
                    "District": row.get(district_column, "All")
                    if district_column
                    else "All",
                    "Category": row.get(category_column, "All")
                    if category_column
                    else "All",
                    "Brand": row.get(brand_column, "All") if brand_column else "All",
                    "Value": float(row[value_column]) * value_multiplier,
                    "Numerator": (
                        float(row[numerator_column]) if numerator_column else None
                    ),
                    "Denominator": (
                        float(row[denominator_column])
                        if denominator_column
                        else None
                    ),
                    "Unit": unit,
                    "MeasureType": measure_type,
                }
            )

    transactions = datasets["aggregated_transaction"]
    append_rows(
        transactions,
        indicator="Transaction count",
        value_column="trans_counts",
        unit="transactions",
        measure_type="Flow",
        category_column="trans_type",
    )
    append_rows(
        transactions,
        indicator="Transaction value (INR)",
        value_column="amount",
        unit="INR",
        measure_type="Flow",
        category_column="trans_type",
    )
    average_ticket = (
        transactions.groupby(
            ["state", "state_slug", "year", "quarter"], as_index=False
        )
        .agg(Numerator=("amount", "sum"), Denominator=("trans_counts", "sum"))
        .rename(columns={"Numerator": "amount", "Denominator": "trans_counts"})
    )
    average_ticket["ticket_size"] = (
        average_ticket["amount"] / average_ticket["trans_counts"]
    )
    append_rows(
        average_ticket,
        indicator="Average ticket size (INR)",
        value_column="ticket_size",
        unit="INR per transaction",
        measure_type="Ratio",
        numerator_column="amount",
        denominator_column="trans_counts",
    )

    map_users = datasets["map_user"]
    state_users = (
        map_users.groupby(
            ["state", "state_slug", "year", "quarter"], as_index=False
        )["registered_user_counts"]
        .sum()
    )
    append_rows(
        state_users,
        indicator="Registered users",
        value_column="registered_user_counts",
        unit="registered users",
        measure_type="Snapshot",
    )
    append_rows(
        map_users,
        indicator="District registered users",
        value_column="registered_user_counts",
        unit="registered users",
        measure_type="Snapshot",
        district_column="district",
    )
    map_transactions = datasets["map_transaction"]
    append_rows(
        map_transactions,
        indicator="District transaction count",
        value_column="trans_counts",
        unit="transactions",
        measure_type="Flow",
        district_column="district",
    )
    append_rows(
        map_transactions,
        indicator="District transaction value (INR)",
        value_column="amount",
        unit="INR",
        measure_type="Flow",
        district_column="district",
    )

    users = datasets["aggregated_user"]
    append_rows(
        users,
        indicator="Device brand users",
        value_column="user_counts",
        unit="reported device users",
        measure_type="Snapshot",
        brand_column="brand",
    )
    append_rows(
        users,
        indicator="Leading device brand share (%)",
        value_column="percentage",
        unit="percentage points",
        measure_type="Share",
        brand_column="brand",
        value_multiplier=100,
    )

    top_transactions = datasets["top_transaction"]
    append_rows(
        top_transactions,
        indicator="Top district transaction count",
        value_column="trans_counts",
        unit="transactions",
        measure_type="Flow",
        district_column="district",
    )
    append_rows(
        top_transactions,
        indicator="Top district transaction value (INR)",
        value_column="amount",
        unit="INR",
        measure_type="Flow",
        district_column="district",
    )
    append_rows(
        datasets["top_user"],
        indicator="Top district registered users",
        value_column="registered_user_counts",
        unit="registered users",
        measure_type="Snapshot",
        district_column="district",
    )

    target = Path(output_file)
    target.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(facts, columns=FACT_COLUMNS).to_csv(target, index=False)
    return len(facts)


if __name__ == "__main__":
    row_count = prepare_powerbi_data()
    print(f"Prepared {row_count:,} Power BI fact rows in {OUTPUT_FILE}")
