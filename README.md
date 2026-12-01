# India Digital Payments Explorer

An independently developed Streamlit analytics dashboard with two separate data
modes:

- The supplied 2018–2022 CSV snapshot, with state exploration, district rankings,
  device-brand views, quarterly trends, and year-over-year KPIs.
- The current official PhonePe Pulse JSON repository, with transactions, users,
  merchant measures, categories, and top state/district views.

The dashboard's code and interface are original; the official mode reads
PhonePe's separately licensed public data and clearly attributes that source.
It does not include or reproduce PhonePe's application code or interface.

The official data's CDLA-Permissive-2.0 agreement is included at
[`docs/CDLA-Permissive-2.0.txt`](docs/CDLA-Permissive-2.0.txt). Official-mode
state exports are packaged with the agreement in a ZIP file.

## Run locally

1. Use Python 3.10 or later.
2. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Start the dashboard from this directory:

   ```powershell
   streamlit run streamlit_app.py
   ```

The six source CSVs are in `data/raw`. The app validates their presence and
required columns when it loads.

To create normalized, BI-friendly copies without changing the source CSVs, run:

```powershell
python prepare_datasets.py
```

The prepared copies are written to `data/processed` with display-ready state and
district names, a stable state slug, and consistent column names. The dashboard
continues to load the unchanged files in `data/raw`.

For the Power BI model, build a long-form fact table from the same validated raw
files:

```powershell
python prepare_powerbi_data.py
```

This writes `data/powerbi/phonepe_facts.csv`. It keeps all 12 supplied indicators
in one table, preserves transaction category/brand/district dimensions, stores
weighted average-ticket numerators and denominators, and labels user/brand
measures as point-in-time snapshots so quarter snapshots are not mistaken for
flow totals. `MapState` is the state-name field aligned to the bundled ADM1
boundary properties. State boundary source and license information are in
`data/geo/ATTRIBUTION.txt`.

The local Power BI Desktop report is `powerbi/PhonePePulseAnalytics.pbix`.
Open it in Power BI Desktop; its source is the prepared fact table above.
The report includes an indicator selector, annual trend, headline card, and
state comparison. Use the indicator selector to change the measure shown.

## Included indicators

The indicator selector includes transaction count, transaction value, average
ticket size, registered users, district transaction count/value/registered
users, device-brand users and share, and the three top-district measures.
Filters cover reporting year, quarter, state/union territory, transaction
category, and device brand. The dashboard also includes KPI cards, YoY
comparison, state-level map markers, quarterly trends, category charts, and
downloadable state and district tables.

## Data interpretation and limitations

- The supplied files are a historical snapshot (2018–2022), not a live feed.
- Select **Official PhonePe Pulse (live JSON)** in the sidebar to use the
  upstream repository. It requires internet access and caches downloaded
  responses for up to six hours. The source data is licensed under
  [CDLA-Permissive-2.0](https://github.com/PhonePe/pulse/blob/main/LICENSE).
- The official repository has restated historical periods and a revised
  transaction-category scheme. Its series is kept separate from the supplied
  CSV snapshot; do not combine or compare values across those sources.
- The official source reports registered merchants as a life-to-date measure.
- The source tables do not include coordinates or polygon boundaries.
  Geographic markers therefore use approximate state centroids; district
  exploration is shown as rankings rather than district-boundary maps.
- Transaction value means the reported value of payments, not PhonePe revenue.
- Device-brand counts follow the source's brand-level reporting and are not
  deduplicated unique people.
- Transaction amounts and counts are summed across quarters when “All quarters”
  is selected. User measures use the latest available quarter in the selected
  year to avoid adding quarterly snapshots together.
- The basemap may require an internet connection to retrieve its tiles.
- The supplied 2018–2022 data does not contain PhonePe revenue. Transaction
  value is payment volume and must not be interpreted as revenue.

## Tests

Run the focused data-processing tests with:

```powershell
python -m unittest discover -s tests
```
