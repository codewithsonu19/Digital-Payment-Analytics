"""Export validated, normalized copies of all supplied PhonePe datasets."""

from __future__ import annotations

from pathlib import Path

from phonepe_data import DATA_FILES, load_datasets


ROOT = Path(__file__).resolve().parent
INPUT_DIR = ROOT / "data" / "raw"
OUTPUT_DIR = ROOT / "data" / "processed"

COLUMN_NAMES = {
    "trans_type": "transaction_type",
    "trans_counts": "transaction_count",
    "amount": "transaction_value_inr",
    "user_counts": "device_user_count",
    "percentage": "reported_share",
    "registered_user_counts": "registered_user_count",
}


def prepare_datasets(
    input_dir: str | Path = INPUT_DIR,
    output_dir: str | Path = OUTPUT_DIR,
) -> dict[str, int]:
    """Write clean, BI-friendly CSVs without changing or overwriting raw inputs."""
    datasets = load_datasets(input_dir)
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)

    row_counts = {}
    for key, filename in DATA_FILES.items():
        frame = datasets[key].drop(columns=["states"]).rename(columns=COLUMN_NAMES)
        first_columns = ["state", "state_slug", "year", "quarter"]
        ordered_columns = first_columns + [
            column for column in frame.columns if column not in first_columns
        ]
        frame = frame[ordered_columns]
        frame.to_csv(target / filename, index=False)
        row_counts[filename] = len(frame)
    return row_counts


if __name__ == "__main__":
    counts = prepare_datasets()
    print(f"Prepared {len(counts)} datasets in {OUTPUT_DIR}:")
    for filename, rows in counts.items():
        print(f"  {filename}: {rows:,} rows")
