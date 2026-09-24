# Glossary

## Definitions

### Wall Street Rating Jargons & Consensus Taxonomy
Financial institutions and research desks categorize investment recommendations into a standardized 5-tier taxonomy:
- Strong Buy (Top Pick / Conviction Buy): Highest conviction rating assigned to top-tier securities anticipated to outpace industry benchmarks substantially.
- Buy / Outperform / Overweight: Bullish outlook expecting risk-adjusted returns to surpass sector medians over a 6 to 12 month horizon.
- Hold / Neutral / Market Perform: Moderate view indicating performance expected to track broader market returns; suggests maintaining existing portfolio weights.
- Underperform / Reduce / Underweight: Bearish expectation of relative lag against peer groups; recommends trimming exposure to mitigate capital loss.
- Sell: Structural downside identified; guidance to liquidate or avoid outright.

### Valuation Multiples & Capital Metrics
Relative valuation employs four complementary multiples to address distinct balance sheet structures:
- Price-to-Sales (P/S): Primary valuation anchor for high-growth software and early-stage cloud platforms operating prior to steady GAAP profitability or positive cash flow generation.
- Forward Price-to-Earnings (Forward P/E): Central multiple for established technology enterprises with transparent earnings profiles and predictable consensus forecasts.
- Price-to-Free Cash Flow (P/FCF): Adjusts for dilution from Stock-Based Compensation (SBC). While GAAP net income or operating cash flow can be flattered by non-cash stock grants, P/FCF isolates genuine cash generation returned to equity holders.
- Price-to-Book (P/B): Key metric for capital-intensive hardware manufacturers and semiconductor foundries, serving as an indicator of cyclical bottoms and replacement asset valuation.
- Enterprise Value (EV): Total firm value calculated as Equity Value plus Net Debt.
- Net Debt: Total debt liabilities minus cash and cash equivalents. A negative net debt figure represents a net cash position.

### Macro & Market Indicators
- NBER Recession Indicator (FRED USREC): Binary time series from the Federal Reserve Bank of St. Louis designating official economic recessions (1 = Recession, 0 = Expansion).
- Normalized Price Ratio: Time series index where closing prices are divided by the initial period price (Base = 1.0) to enable direct multi-stock performance comparison.
- Implied Fair Value: Equity value per share derived from discounted future cash flows or sector median multiple application.

---

## Methodologies

### Relative Valuation & Return Treemap Matrix
- S&P 500 Market Cap Ranking: Tracks company standing relative to S&P 500 constituents using latest outstanding share and price data.
- Sector-based Grouping: Hierarchical aggregation categorizing stocks by GICS sector.
- Dynamic Sizing & Coloration: Treemap rectangle dimensions scale with current market capitalization, while color shading visualizes returns across chosen windows (1D, 1W, 1M, 1Y).

### Discounted Cash Flow (DCF) Absolute Valuation Engine
The absolute valuation model calculates intrinsic share worth via a 2-stage Free Cash Flow to Firm (FCFF) architecture:

#### Discrete 5-Year Cash Flow Discounting
For discrete projection years t = 1 to 5:
- Discount Factor: DF_t = 1 / (1 + WACC)^t
- Present Value: PV(FCF_t) = FCF_t * DF_t
- Cumulative 5-Year PV: Sum_PV = Sum(PV(FCF_t)) for t in [1, 5]

#### Terminal Value (Gordon Growth Model)
Captures firm value beyond the discrete 5-year projection period:
- Nominal Terminal Value: TV_nominal = (FCF_5 * (1 + g)) / (WACC - g)
- Present Value of Terminal Value: PV(TV) = TV_nominal / (1 + WACC)^5

#### Balance Sheet Bridge & Share Fair Value
- Enterprise Value (EV): EV = Sum_PV + PV(TV)
- Equity Value: Equity Value = Enterprise Value - Net Debt
- Implied Price per Share: Implied Price = Equity Value / Shares Outstanding
- Valuation Discrepancy:
  - Overvalued: Market Price > Implied Price
  - Undervalued: Market Price <= Implied Price
  - Valuation Multiple: Market Price / Implied Price

### Gordon Growth Model & Implied ROE Derivation
Derives the long-term sustainable return on equity required to justify the current market price-to-book multiple:
- Analytical Foundation: P_0 / B_0 = (ROE - g) / (r - g) where r represents cost of equity (WACC) and g is perpetual growth.
- Implied ROE Formulation: Implied ROE = g + (P_0 / B_0) * (r - g)
- Cross-Check Benchmark: Compares market-implied required ROE against the company actual trailing ROE to assess valuation optimism or capital efficiency expectations.

### Analyst Optimism Bias & Macro Contingency Matrix
Consensus forecasts systematically exhibit upward bias during economic expansions that compresses during contractions:

#### Empirical Horizon Comparison
For an analyst report published at date T with target price PT:
- Observation Horizon: Realized price PR is sampled at T + H, where H in [Same Day, 1 Week, 1 Month, 3 Months, 6 Months].
- Optimism Classification: PT > PR (Target price exceeded realized market price).
- Pessimism Classification: PT <= PR (Target price was conservative or achieved).

#### Economic State Partitioning
- Macro state at report date T is mapped via FRED USREC:
  - Expansion State: USREC = 0
  - Recession State: USREC = 1

#### Conditional Probability Formulations
- P(Optimism | Not Recession) = Count(Optimism in Expansion) / Count(Total Reports in Expansion)
- P(Optimism | Recession) = Count(Optimism in Recession) / Count(Total Reports in Recession)
- P(Pessimism | Not Recession) = Count(Pessimism in Expansion) / Count(Total Reports in Expansion)
- P(Pessimism | Recession) = Count(Pessimism in Recession) / Count(Total Reports in Recession)

### Peer Group Price Comparison & Outperformance Tracking
- Baseline Normalization: P_norm(t) = P(t) / P(0)
- Ex-Target Peer Average: When evaluating stock X, the peer benchmark is computed as the arithmetic mean of all other selected watchlist constituents excluding stock X.
- Metric Highlights: Automatically computes the highest (Best Stock) and lowest (Worst Stock) cumulative returns across the selected horizon.

---

## Development Log

### Data Providers & Longitudinal Coverage Strategy
- Scraping Limitations: Public endpoints from Benzinga and TipRanks restrict accessible rating records to rolling 1-to-12-month windows without enterprise API subscriptions.
- Longitudinal Engine: yfinance upgrades_downgrades interface provides 7 to 10+ years of historical analyst actions, enabling multi-cycle optimism testing.
- Macro Ingestion: Official NBER recession indicators are retrieved directly from the Federal Reserve Bank of St. Louis (FRED USREC) public CSV endpoint.

### Storage Architecture & Edge Optimization
- Columnar Database: Embedded DuckDB instance (data/stocks.duckdb) manages structured analytics, high-speed filtering, and persistent table state.
- Columnar File Cache: Snapshot tables and metadata are stored in Apache Parquet format with Zstandard (ZSTD) and Snappy compression to minimize local disk footprint on Hugging Face Spaces.
- Latency Reduction: In-memory query execution against Parquet files avoids repetitive external network calls upon UI interaction.

### Modular System Architecture
- Directory Decoupling: UI modules reside under pages/ while backend ingestion, storage, and economic indicator logic are encapsulated in data/pipeline.py.
- Gradio Blocks Integration: Tabular architecture mapped across 5 focused tabs (Relative, Absolute, Analyst, Price Chart, Glossary & Methodology).
- Clean Environment: Isolated virtual environment (.venv) with strictly declared production dependencies in requirements.txt.
