import pandas as pd
import numpy as np
import plotly.graph_objects as go
import yfinance as yf
from data import pipeline

HORIZON_MAP = {
    "Same Day": 0,
    "1 Week": 7,
    "1 Month": 30,
    "3 Months": 90,
    "6 Months": 180,
}


def compute_zigzag_regimes(spy_df: pd.DataFrame, threshold_pct: float = 8.0):
    if spy_df is None or spy_df.empty or len(spy_df) < 2:
        return pd.Series(dtype=int), []

    df = spy_df.sort_values("date").reset_index(drop=True)
    dates = df["date"].to_list()
    prices = df["close"].astype(float).to_numpy()
    threshold = max(float(threshold_pct), 0.1) / 100.0

    pivots = []  # list of (idx, "peak" | "trough")
    trend = 0    # 0=unknown, 1=up, -1=down
    high_idx = 0
    low_idx = 0
    pivot_idx = 0
    pivot_price = prices[0]

    for i in range(1, len(prices)):
        p = prices[i]
        if trend == 0:
            if p >= prices[high_idx]:
                high_idx = i
            if p <= prices[low_idx]:
                low_idx = i
            if p >= prices[low_idx] * (1.0 + threshold):
                pivots.append((low_idx, "trough"))
                trend = 1
                pivot_idx = i
                pivot_price = p
            elif p <= prices[high_idx] * (1.0 - threshold):
                pivots.append((high_idx, "peak"))
                trend = -1
                pivot_idx = i
                pivot_price = p
        elif trend == 1:
            if p >= pivot_price:
                pivot_idx = i
                pivot_price = p
            elif p <= pivot_price * (1.0 - threshold):
                pivots.append((pivot_idx, "peak"))
                trend = -1
                pivot_idx = i
                pivot_price = p
        else:
            if p <= pivot_price:
                pivot_idx = i
                pivot_price = p
            elif p >= pivot_price * (1.0 + threshold):
                pivots.append((pivot_idx, "trough"))
                trend = 1
                pivot_idx = i
                pivot_price = p

    is_bear = np.zeros(len(prices), dtype=int)
    if pivots:
        # Before first confirmed pivot
        first_idx, first_kind = pivots[0]
        if first_kind == "trough":
            is_bear[:first_idx] = 1

        # Between consecutive confirmed pivots
        for (i0, k0), (i1, _) in zip(pivots, pivots[1:]):
            if k0 == "peak":
                is_bear[i0:i1] = 1
            else:
                is_bear[i0:i1] = 0

        # Tail after last confirmed pivot
        last_idx, last_kind = pivots[-1]
        if last_kind == "peak":
            is_bear[last_idx:] = 1
        else:
            is_bear[last_idx:] = 0

    bear_blocks = []
    in_bear = False
    start_dt = None
    for dt, flag in zip(dates, is_bear):
        if flag == 1 and not in_bear:
            in_bear = True
            start_dt = dt
        elif flag == 0 and in_bear:
            in_bear = False
            bear_blocks.append((start_dt, dt))
    if in_bear and start_dt is not None:
        bear_blocks.append((start_dt, dates[-1]))

    regime_series = pd.Series(is_bear, index=pd.DatetimeIndex(dates))
    return regime_series, bear_blocks


def analyze_analyst_targets(
    ticker: str,
    horizon_label: str = "3 Months",
    zigzag_threshold: float = 8.0,
):
    ticker = ticker.strip().upper()
    horizon_days = HORIZON_MAP.get(horizon_label, 90)

    try:
        tk = yf.Ticker(ticker)
        ud = tk.upgrades_downgrades
        hist = tk.history(period="10y")
        splits = tk.splits
    except Exception as e:
        print(f"Error fetching data for {ticker}: {e}")
        ud = None
        hist = None
        splits = None

    if hist is None or hist.empty:
        empty_fig = go.Figure().update_layout(title=f"Price history not found for {ticker}")
        empty_table = pd.DataFrame([{"Notice": "Unable to load data."}])
        return empty_fig, empty_table, empty_table

    if hist.index.tz is not None:
        hist.index = hist.index.tz_localize(None)

    if splits is not None and not splits.empty:
        if splits.index.tz is not None:
            splits.index = splits.index.tz_localize(None)
        splits = splits.sort_index()

    spy_df = pipeline.get_spy_history()
    is_bear_series, bear_blocks = compute_zigzag_regimes(spy_df, zigzag_threshold)

    plot_targets = []
    eval_targets = []
    if ud is not None and not ud.empty and "currentPriceTarget" in ud.columns:
        ud_clean = ud[ud["currentPriceTarget"] > 0].copy()
        if ud_clean.index.tz is not None:
            ud_clean.index = ud_clean.index.tz_localize(None)

        hist_close_series = hist["Close"].dropna()
        earliest_price_date = hist_close_series.index[0]
        latest_price_date = hist_close_series.index[-1]

        for report_date, row in ud_clean.iterrows():
            if report_date < earliest_price_date:
                continue

            target_px = float(row["currentPriceTarget"])
            if splits is not None and not splits.empty:
                subsequent_splits = splits[splits.index > report_date]
                if not subsequent_splits.empty:
                    factor = float(subsequent_splits.prod())
                    if factor > 0:
                        target_px = target_px / factor

            firm = str(row.get("Firm", "Unknown"))
            to_grade = str(row.get("ToGrade", ""))

            plot_targets.append({
                "report_date": report_date,
                "firm": firm,
                "to_grade": to_grade,
                "target_price": target_px,
            })

            eval_date = report_date + pd.Timedelta(days=horizon_days)
            if eval_date > latest_price_date:
                continue

            try:
                matched_price = hist_close_series.asof(eval_date)
            except Exception:
                matched_price = None

            if matched_price is None or np.isnan(matched_price):
                continue

            regime_val = is_bear_series.asof(report_date) if not is_bear_series.empty else 0
            is_bear = int(regime_val) if regime_val is not None and not np.isnan(regime_val) else 0

            is_optimism = target_px > matched_price

            eval_targets.append({
                "report_date": report_date,
                "firm": firm,
                "to_grade": to_grade,
                "target_price": target_px,
                "eval_price": matched_price,
                "is_bear": is_bear,
                "is_optimism": is_optimism,
            })

    plot_df = pd.DataFrame(plot_targets)
    target_df = pd.DataFrame(eval_targets)

    # 1. Plotly Time-series price target chart
    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=hist.index,
            y=hist["Close"],
            mode="lines",
            name="Actual Close Price",
            line=dict(color="#2563EB", width=1.8),
        )
    )

    if not plot_df.empty:
        fig.add_trace(
            go.Scatter(
                x=plot_df["report_date"],
                y=plot_df["target_price"],
                mode="markers",
                name="Analyst Target Price",
                marker=dict(
                    color="#DC2626",
                    size=6,
                    opacity=0.75,
                    symbol="circle",
                ),
                text=[
                    f"Firm: {r['firm']}<br>Rating: {r['to_grade']}<br>Target: ${r['target_price']:.2f}"
                    for _, r in plot_df.iterrows()
                ],
                hoverinfo="text+x+y",
            )
        )

    chart_start = hist.index[0]
    chart_end = hist.index[-1]
    for start_dt, end_dt in bear_blocks:
        if end_dt < chart_start or start_dt > chart_end:
            continue
        fig.add_vrect(
            x0=max(start_dt, chart_start),
            x1=min(end_dt, chart_end),
            fillcolor="gray",
            opacity=0.18,
            line_width=0,
            annotation_text="Bear",
            annotation_position="top left",
        )

    fig.update_layout(
        title=f"{ticker} Analyst Price Targets vs Actual Price (Gray Shading: SPY Bear Regime, ZigZag {float(zigzag_threshold):.0f}%)",
        xaxis_title="Date",
        yaxis_title="Price ($ USD)",
        hovermode="x unified",
        margin=dict(t=50, l=40, r=20, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )

    # 2. Optimism bias contingency table
    if target_df.empty:
        summary_table = pd.DataFrame([{"Notice": "Insufficient target price sample size."}])
        return fig, summary_table, summary_table

    bull_df = target_df[target_df["is_bear"] == 0]
    bear_df = target_df[target_df["is_bear"] == 1]

    bull_total = len(bull_df)
    bear_total = len(bear_df)
    grand_total = len(target_df)

    opt_bull = int(bull_df["is_optimism"].sum())
    pess_bull = bull_total - opt_bull

    opt_bear = int(bear_df["is_optimism"].sum())
    pess_bear = bear_total - opt_bear

    total_opt = opt_bull + opt_bear
    total_pess = pess_bull + pess_bear

    prob_opt_given_bull = (opt_bull / bull_total * 100.0) if bull_total > 0 else 0.0
    prob_pess_given_bull = (pess_bull / bull_total * 100.0) if bull_total > 0 else 0.0

    prob_opt_given_bear = (opt_bear / bear_total * 100.0) if bear_total > 0 else 0.0
    prob_pess_given_bear = (pess_bear / bear_total * 100.0) if bear_total > 0 else 0.0

    table_data = [
        {
            "Metric": "Optimism Bias Count",
            "Bull": f"{opt_bull}",
            "Bear": f"{opt_bear}",
            "Total": f"{total_opt}",
        },
        {
            "Metric": "Pessimism / Conservative Count",
            "Bull": f"{pess_bull}",
            "Bear": f"{pess_bear}",
            "Total": f"{total_pess}",
        },
        {
            "Metric": "Total Sample",
            "Bull": f"{bull_total}",
            "Bear": f"{bear_total}",
            "Total": f"{grand_total}",
        },
        {
            "Metric": f"P(Optimism | Regime) [Horizon: {horizon_label}]",
            "Bull": f"{prob_opt_given_bull:.1f}%",
            "Bear": f"{prob_opt_given_bear:.1f}%",
            "Total": f"{(total_opt / grand_total * 100):.1f}%",
        },
        {
            "Metric": f"P(Pessimism | Regime) [Horizon: {horizon_label}]",
            "Bull": f"{prob_pess_given_bull:.1f}%",
            "Bear": f"{prob_pess_given_bear:.1f}%",
            "Total": f"{(total_pess / grand_total * 100):.1f}%",
        },
    ]

    summary_table = pd.DataFrame(table_data)

    # 3. Yearly breakdown table
    target_df = target_df.copy()
    target_df["year"] = target_df["report_date"].dt.year
    yearly_rows = []
    for year, grp in target_df.groupby("year", sort=True):
        n = len(grp)
        opt_cnt = int(grp["is_optimism"].sum())
        pess_cnt = n - opt_cnt
        bear_cnt = int(grp["is_bear"].sum())
        avg_target = float(grp["target_price"].mean())
        avg_eval = float(grp["eval_price"].mean())
        avg_bias_pct = float(((grp["target_price"] / grp["eval_price"] - 1.0) * 100.0).mean())
        yearly_rows.append({
            "Year": str(year),
            "Sample": n,
            "Opt / Pess": f"{opt_cnt} / {pess_cnt}",
            "P(Optimism)": f"{(opt_cnt / n * 100.0):.1f}%",
            "Avg Target": f"${avg_target:.2f}",
            "Avg Eval Price": f"${avg_eval:.2f}",
            "Avg Bias (%)": f"{avg_bias_pct:+.1f}%",
            "Bear Samples": f"{bear_cnt} / {n}",
        })

    yearly_table = pd.DataFrame(yearly_rows)
    return fig, summary_table, yearly_table
