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


def analyze_analyst_targets(ticker: str, horizon_label: str = "3 Months"):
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
        return empty_fig, empty_table

    if hist.index.tz is not None:
        hist.index = hist.index.tz_localize(None)

    if splits is not None and not splits.empty:
        if splits.index.tz is not None:
            splits.index = splits.index.tz_localize(None)
        splits = splits.sort_index()

    usrec_df = pipeline.get_usrec_data().sort_values("observation_date")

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

            rec_match = usrec_df[usrec_df["observation_date"] <= report_date]
            is_recession = int(rec_match.iloc[-1]["USREC"]) if not rec_match.empty else 0

            is_optimism = target_px > matched_price

            eval_targets.append({
                "report_date": report_date,
                "firm": firm,
                "to_grade": to_grade,
                "target_price": target_px,
                "eval_price": matched_price,
                "is_recession": is_recession,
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

    recession_blocks = []
    in_rec = False
    start_rec = None
    for _, r in usrec_df[usrec_df["observation_date"] >= hist.index[0]].iterrows():
        if r["USREC"] == 1 and not in_rec:
            in_rec = True
            start_rec = r["observation_date"]
        elif r["USREC"] == 0 and in_rec:
            in_rec = False
            recession_blocks.append((start_rec, r["observation_date"]))
    if in_rec and start_rec:
        recession_blocks.append((start_rec, usrec_df.iloc[-1]["observation_date"]))

    for start_dt, end_dt in recession_blocks:
        fig.add_vrect(
            x0=start_dt,
            x1=end_dt,
            fillcolor="gray",
            opacity=0.18,
            line_width=0,
            annotation_text="Recession",
            annotation_position="top left",
        )

    fig.update_layout(
        title=f"{ticker} Analyst Price Targets vs Actual Price (Gray Shading: NBER Recession)",
        xaxis_title="Date",
        yaxis_title="Price ($ USD)",
        hovermode="x unified",
        margin=dict(t=50, l=40, r=20, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )

    # 2. Optimism bias contingency table
    if target_df.empty:
        summary_table = pd.DataFrame([{"Notice": "Insufficient target price sample size."}])
        return fig, summary_table

    not_rec_df = target_df[target_df["is_recession"] == 0]
    rec_df = target_df[target_df["is_recession"] == 1]

    not_rec_total = len(not_rec_df)
    rec_total = len(rec_df)
    grand_total = len(target_df)

    opt_not_rec = int(not_rec_df["is_optimism"].sum())
    pess_not_rec = not_rec_total - opt_not_rec

    opt_rec = int(rec_df["is_optimism"].sum())
    pess_rec = rec_total - opt_rec

    total_opt = opt_not_rec + opt_rec
    total_pess = pess_not_rec + pess_rec

    prob_opt_given_not_rec = (opt_not_rec / not_rec_total * 100.0) if not_rec_total > 0 else 0.0
    prob_pess_given_not_rec = (pess_not_rec / not_rec_total * 100.0) if not_rec_total > 0 else 0.0

    prob_opt_given_rec = (opt_rec / rec_total * 100.0) if rec_total > 0 else 0.0
    prob_pess_given_rec = (pess_rec / rec_total * 100.0) if rec_total > 0 else 0.0

    table_data = [
        {
            "Metric": "Optimism Bias Count",
            "Not Recession": f"{opt_not_rec}",
            "Recession": f"{opt_rec}",
            "Total": f"{total_opt}",
        },
        {
            "Metric": "Pessimism / Conservative Count",
            "Not Recession": f"{pess_not_rec}",
            "Recession": f"{pess_rec}",
            "Total": f"{total_pess}",
        },
        {
            "Metric": "Total Sample",
            "Not Recession": f"{not_rec_total}",
            "Recession": f"{rec_total}",
            "Total": f"{grand_total}",
        },
        {
            "Metric": f"P(Optimism | State) [Horizon: {horizon_label}]",
            "Not Recession": f"{prob_opt_given_not_rec:.1f}%",
            "Recession": f"{prob_opt_given_rec:.1f}%",
            "Total": f"{(total_opt / grand_total * 100):.1f}%",
        },
        {
            "Metric": f"P(Pessimism | State) [Horizon: {horizon_label}]",
            "Not Recession": f"{prob_pess_given_not_rec:.1f}%",
            "Recession": f"{prob_pess_given_rec:.1f}%",
            "Total": f"{(total_pess / grand_total * 100):.1f}%",
        },
    ]

    summary_table = pd.DataFrame(table_data)
    return fig, summary_table
