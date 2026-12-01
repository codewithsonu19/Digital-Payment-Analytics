import tempfile
import unittest
from pathlib import Path

import pandas as pd

from prepare_powerbi_data import prepare_powerbi_data
from prepare_datasets import prepare_datasets
from phonepe_data import load_datasets, metric_breakdown, metric_by_state, metric_trend, yoy_change


def write_source_files(directory: Path) -> None:
    frames = {
        "aggregated_transaction.csv": pd.DataFrame(
            [
                ["andhra-pradesh", 2020, 1, "Peer-to-peer payments", 2, 100],
                ["andhra-pradesh", 2020, 2, "Peer-to-peer payments", 3, 200],
                ["andhra-pradesh", 2021, 1, "Peer-to-peer payments", 6, 600],
            ],
            columns=["states", "year", "quarter", "trans_type", "trans_counts", "amount"],
        ),
        "aggregated_user.csv": pd.DataFrame(
            [
                ["andhra-pradesh", 2020, 4, "Brand A", 60, 0.6],
                ["andhra-pradesh", 2020, 4, "Brand B", 40, 0.4],
                ["andhra-pradesh", 2021, 4, "Brand A", 70, 0.7],
                ["andhra-pradesh", 2021, 4, "Brand B", 30, 0.3],
            ],
            columns=["states", "year", "quarter", "brand", "user_counts", "percentage"],
        ),
        "map_transaction.csv": pd.DataFrame(
            [
                ["andhra-pradesh", 2020, 1, "sample-district", 2, 100],
                ["andhra-pradesh", 2020, 2, "sample-district", 3, 200],
            ],
            columns=["states", "year", "quarter", "district", "trans_counts", "amount"],
        ),
        "map_user.csv": pd.DataFrame(
            [
                ["andhra-pradesh", 2020, 4, "sample-district", 100],
                ["andhra-pradesh", 2021, 4, "sample-district", 150],
            ],
            columns=["states", "year", "quarter", "district", "registered_user_counts"],
        ),
        "top_transaction.csv": pd.DataFrame(
            [["andhra-pradesh", 2020, 1, "sample-district", 2, 100]],
            columns=["states", "year", "quarter", "district", "trans_counts", "amount"],
        ),
        "top_user.csv": pd.DataFrame(
            [["andhra-pradesh", 2020, 4, "sample-district", 100]],
            columns=["states", "year", "quarter", "district", "registered_user_counts"],
        ),
    }
    for filename, frame in frames.items():
        frame.insert(0, "Unnamed: 0", range(len(frame)))
        frame.to_csv(directory / filename, index=False)


class PhonePeDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.data_path = Path(self.temporary_directory.name)
        write_source_files(self.data_path)
        self.datasets = load_datasets(self.data_path)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_loader_removes_export_index_and_normalizes_names(self) -> None:
        transaction = self.datasets["aggregated_transaction"]
        self.assertNotIn("Unnamed: 0", transaction.columns)
        self.assertEqual(transaction["state"].unique().tolist(), ["Andhra Pradesh"])
        self.assertEqual(
            self.datasets["map_transaction"]["district"].iloc[0], "Sample District"
        )

    def test_transaction_totals_and_average_ticket_use_weighted_sums(self) -> None:
        count = metric_by_state(
            self.datasets, "Transaction count", year=2020
        ).iloc[0]["metric_value"]
        ticket = metric_by_state(
            self.datasets, "Average ticket size (INR)", year=2020
        ).iloc[0]["metric_value"]
        self.assertEqual(count, 5)
        self.assertEqual(ticket, 60)

    def test_user_metrics_use_latest_quarter_snapshot(self) -> None:
        registered = metric_by_state(
            self.datasets, "Registered users", year=2021
        ).iloc[0]["metric_value"]
        brand_users = metric_by_state(
            self.datasets, "Device brand users", year=2020
        ).iloc[0]["metric_value"]
        leading_share = metric_by_state(
            self.datasets, "Leading device brand share (%)", year=2021
        ).iloc[0]["metric_value"]
        self.assertEqual(registered, 150)
        self.assertEqual(brand_users, 100)
        self.assertAlmostEqual(leading_share, 0.7)

    def test_district_breakdown_aggregates_quarters_and_trend_keeps_snapshots(self) -> None:
        districts, _ = metric_breakdown(
            self.datasets, "District transaction count", year=2020
        )
        self.assertEqual(districts.iloc[0]["metric_value"], 5)
        trend = metric_trend(self.datasets, "Registered users")
        self.assertEqual(trend["metric_value"].tolist(), [100, 150])

    def test_yoy_is_undefined_without_a_nonzero_baseline(self) -> None:
        self.assertAlmostEqual(yoy_change(120, 100), 20)
        self.assertIsNone(yoy_change(100, 0))

    def test_prepared_exports_are_normalized_and_preserve_rows(self) -> None:
        output_path = self.data_path / "processed"
        row_counts = prepare_datasets(self.data_path, output_path)
        prepared = pd.read_csv(output_path / "aggregated_transaction.csv")
        self.assertEqual(row_counts["aggregated_transaction.csv"], 3)
        self.assertEqual(len(prepared), 3)
        self.assertNotIn("Unnamed: 0", prepared.columns)
        self.assertNotIn("states", prepared.columns)
        self.assertIn("transaction_value_inr", prepared.columns)
        self.assertEqual(prepared["state"].iloc[0], "Andhra Pradesh")
        self.assertEqual(prepared["state_slug"].iloc[0], "andhra-pradesh")

    def test_powerbi_export_keeps_weighted_ratios_and_snapshot_types(self) -> None:
        output_file = self.data_path / "powerbi" / "facts.csv"
        row_count = prepare_powerbi_data(self.data_path, output_file)
        facts = pd.read_csv(output_file)
        self.assertEqual(row_count, len(facts))

        tickets = facts.loc[
            (facts["Indicator"] == "Average ticket size (INR)")
            & (facts["Year"] == 2020)
        ]
        self.assertEqual(tickets["Numerator"].sum(), 300)
        self.assertEqual(tickets["Denominator"].sum(), 5)
        self.assertTrue((tickets["MeasureType"] == "Ratio").all())

        users = facts.loc[facts["Indicator"] == "Registered users"]
        self.assertTrue((users["MeasureType"] == "Snapshot").all())
        self.assertEqual(users.iloc[0]["Value"], 100)
        self.assertEqual(users.iloc[0]["MapState"], "Andhra Pradesh")

        share = facts.loc[
            (facts["Indicator"] == "Leading device brand share (%)")
            & (facts["Brand"] == "Brand A")
        ].iloc[0]
        self.assertEqual(share["Value"], 60)


if __name__ == "__main__":
    unittest.main()
