import unittest

from official_pulse import (
    _data_path,
    normalize_period,
    parse_top_rows,
)


def make_official_payloads() -> dict:
    states = ["andhra pradesh", "dadra & nagar haveli & daman & diu"]
    transaction_map = {
        "data": {
            "hoverDataList": [
                {
                    "name": state,
                    "metric": [
                        {
                            "type": "TOTAL",
                            "count": index * 100,
                            "amount": index * 5000.5,
                        }
                    ],
                }
                for index, state in enumerate(states, start=1)
            ]
        }
    }

    def registration_map(value: int, state_names: list[str] = states) -> dict:
        return {
            "data": {
                "hoverData": {
                    state: {"registeredCount": value + index}
                    for index, state in enumerate(state_names)
                }
            }
        }

    def top_payload(metric: str, values: list[int]) -> dict:
        if metric == "transaction":
            states_rows = [
                {"entityName": "andhra pradesh", "metric": {"type": "TOTAL", "count": values[0]}}
            ]
            districts = [
                {"entityName": "vijayawada district", "metric": {"type": "TOTAL", "count": values[0]}}
            ]
        else:
            states_rows = [{"name": "andhra pradesh", "registeredCount": values[0]}]
            districts = [{"name": "vijayawada district", "registeredCount": values[0]}]
        return {"data": {"states": states_rows, "districts": districts}}

    return {
        "map_transaction": transaction_map,
        "map_user": registration_map(1000),
        "map_merchant": registration_map(10, states[:1]),
        "aggregate_transaction": {
            "data": {
                "transactionData": [
                    {
                        "name": "P2P",
                        "paymentInstruments": [{"type": "TOTAL", "count": 90}],
                    },
                    {
                        "name": "Retail",
                        "paymentInstruments": [{"type": "TOTAL", "count": 60}],
                    },
                ]
            }
        },
        "aggregate_user": {"data": {"aggregated": {"registeredCount": 2000}}},
        "aggregate_merchant": {"data": {"aggregated": {"registeredCount": 20}}},
        "top_transaction": top_payload("transaction", [100]),
        "top_user": top_payload("user", [1000]),
        "top_merchant": top_payload("merchant", [10]),
    }


class OfficialPulseTests(unittest.TestCase):
    def test_paths_follow_official_repository_layout(self) -> None:
        self.assertEqual(
            _data_path("map", "transaction", 2026, 3),
            "map/transaction/hover/country/india/2026/3.json",
        )
        self.assertEqual(
            _data_path("top", "merchant", 2025, 4),
            "top/merchant/country/india/2025/4.json",
        )

    def test_normalization_handles_official_maps_categories_and_rankings(self) -> None:
        period = normalize_period(make_official_payloads())
        self.assertEqual(
            period["states"]["state"].tolist(),
            ["Andhra Pradesh", "Dadra & Nagar Haveli and Daman & Diu"],
        )
        self.assertEqual(
            period["states"]["transaction_count"].tolist(), [100, 200]
        )
        self.assertEqual(period["states"]["registered_merchants"].notna().sum(), 1)
        self.assertEqual(period["registered_users"], 2000)
        self.assertEqual(period["registered_merchants"], 20)
        self.assertEqual(period["categories"]["category"].tolist(), ["P2P", "Retail"])
        self.assertEqual(period["categories"]["transaction_count"].tolist(), [90, 60])
        self.assertEqual(
            period["top_transaction_districts"]["name"].tolist(),
            ["Vijayawada District"],
        )
        self.assertEqual(
            period["top_merchant_states"]["value"].tolist(),
            [10],
        )

    def test_top_schema_parses_transaction_and_registration_shapes(self) -> None:
        payloads = make_official_payloads()
        transactions = parse_top_rows(
            payloads["top_transaction"], metric="transaction", dimension="states"
        )
        merchants = parse_top_rows(
            payloads["top_merchant"], metric="merchant", dimension="states"
        )
        self.assertEqual(transactions.iloc[0]["value"], 100)
        self.assertEqual(merchants.iloc[0]["value"], 10)


if __name__ == "__main__":
    unittest.main()
