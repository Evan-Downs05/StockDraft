# StockDraft V1

ACCT 3343 long analysis application — financial engine and dynamic screening dashboard.

## Deploy to Streamlit Community Cloud

1. Create a **new** GitHub repository named `stockdraft` (do not replace your previous class app).
2. Upload `app.py`, `engine.py`, `data.py`, `requirements.txt`, `tickers.csv`, `README.md`, and optionally `test_engine.py` to the repository root. Commit them to `main`. Do not upload the ZIP itself.
3. At https://share.streamlit.io/ create an app, choose the repository, branch `main`, main file path `app.py`. Deploy with Python 3.11 or 3.12 if available.
4. The default is **Fictional demo**. Test changing factor weights and filters, selecting a company, and viewing Data quality.
5. Select **Yahoo Finance — fetch batch** in the sidebar. Start with 5–10 tickers. Click Fetch Yahoo data. Inspect any collection issues and coverage. Additional batches merge into your current session. Export the reusable raw metrics snapshot in the Data quality tab. To load it later, use **Yahoo Finance — CSV snapshot**. Do not confuse the raw snapshot with the screened rankings export.

## Local / optional Colab collection

```sh
pip install -r requirements.txt
python -m unittest -v test_engine.py
streamlit run app.py
```

To create a reusable snapshot without the Streamlit interface:

```sh
python data.py --limit 10 --offset 0
python data.py --limit 10 --offset 10
python data.py --symbols "AAPL MSFT AMZN" --output financial_snapshot.csv
```

Successful batches merge by ticker; the newest successfully fetched row replaces that ticker's previous row. Each invocation writes a separate latest-batch error report (`financial_snapshot_errors.csv`). Retry failures in later small batches instead of repeatedly requesting the full universe. Download/upload the snapshot privately in Streamlit. Check Yahoo's data-use terms before publishing data, particularly if hosting a public app; yfinance is an unofficial interface intended for research/educational use, and Yahoo data can be subject to personal-use restrictions. Do not commit snapshots with data you lack permission to distribute. Session data is not persistent across browser/server resets; save an export.

## Scope and methodology

- 370 manually assembled candidate US-listed equity symbols (not a verified current index or complete market). Some symbols may be stale, delisted, changed or unsuitable; collector reports failures. Custom symbols accepted in small batches. CROX, MKSI, MKS, MKS.L and APA are conservatively excluded pending confirmation of pitch tickers.
- Yahoo Finance / yfinance only for real financial data; demo is separately labeled and reproducible, with 48 fictional companies. No live data bundled.
- 34 displayed financial metrics, 25 scored metrics, seven factors, three summary ratings. Ratios use most recent annual financials, not TTM, with exact fiscal date matching across statements and contiguous annual periods where available. Current market cap and closing price are separately dated. Financial currency must match quote currency for valuation; currency mismatches excluded. Banks, insurers, real estate excluded from the nonfinancial-company methodology. Price history is trailing one year, using adjusted close for risk and historical returns; beta uses matched daily SPY adjusted returns (minimum 180 observations). Return period may be shorter than a full calendar year if history is incomplete.
- Metric percentiles are oriented toward higher attractiveness. Each uses industry peers with >=5 observations, else sector peers with >=5, else the full rankable dataset. Small peer groups and ranks across different peer groups limit comparability; scores do not represent probabilities. Missing metric score = 25. Default minimum coverage = 70% across 25 metrics. Data quality, currency and staleness affect eligibility. Reference set is recalculated when coverage changes; normal screening filters don't change the reference set. Weights are normalized; a zero total is rejected.
- Negative earnings do not produce a misleading negative P/E; earnings yield remains signed. Negative or zero base for growth ratios is treated as unavailable. ROE uses positive average book equity; estimated ROIC = operating income × (1 − estimated effective tax rate) / average (debt + book equity − cash). Tax assumption fallback = 25%; flagged. Free cash flow = operating cash flow − absolute capital expenditure. EV estimate = market cap + debt − cash; excludes minority interests and preferred equity. Interest coverage uses operating income / absolute interest expense. DuPont uses net margin × asset turnover × equity multiplier. Earnings quality uses cash conversion, accruals and a Piotroski-style nine-test score; reported ordinary shares proxy for issuance may be affected by splits and buybacks. Full score is unavailable if any test is missing. See engine.py for exact formulas. Some factor metrics overlap (e.g., P/E and earnings yield), and equal within-factor weights are initial design assumptions; calibrate after lecture review.
- Quality = equal mean of profitability, financial strength, earnings quality and stability. Value = valuation factor. Match = weighted factor scores. Research labels are provisional heuristic classifications: BUY research if match ≥65, quality ≥55, value ≥55; SELL/avoid research if value <25 and quality <45. These are educational flags, not validated forecasts or instructions to trade. No guarantees; no actual securities transactions.

## Files

- `app.py` — Streamlit UI: data modes, interactive weights/filters, rankings, reports, audit, methodology, exports.
- `engine.py` — reusable financial calculations, demo, ranking engine.
- `data.py` — Yahoo data retrieval and incremental CLI collector.
- `tickers.csv` — candidate ticker universe.
- `requirements.txt` — dependencies (version ranges; pin after deployed testing).
- `test_engine.py` — nine offline unit tests.

## Verification and next steps

Python compilation and nine offline unit tests passed in the creation environment. Streamlit and yfinance were not installed there, so live requests and actual Streamlit rendering have not been tested. Test the demo first and collect a real batch; examine data quality and validate a few ratios against Yahoo's financial statements before relying on results. No course slides have been incorporated yet; verify that chosen techniques match ACCT 3343's lectures before submission. V2: questionnaire, profile mapping and sports-style stock cards. V3: deeper DCF/valuation, comparisons and similarity. V4: simulated portfolio and watchlist. V5: secure authentication/persistence and visual polish.
