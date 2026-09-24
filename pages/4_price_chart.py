import pandas as pd
import numpy as np
import yfinance as yf
import plotly.graph_objects as go
from plotly.subplots import make_subplots

HORIZON_MAP = {
    "1 Month": "1mo",
    "3 Months": "3mo",
    "6 Months": "6mo",
    "1 Year": "1y",
    "5 Years": "5y",
    "10 Years": "10y",
}


def build_price_comparison(tickers: list, horizon_label: str = "6 Months"):
    tickers = [t.strip().upper() for t in tickers if t.strip()][:6]
    if not tickers:
        empty_fig = go.Figure().update_layout(title="No tickers selected.")
        return empty_fig, empty_fig, "-", "-", pd.DataFrame()

    period = HORIZON_MAP.get(horizon_label, "6mo")

    try:
        download_data = yf.download(tickers, period=period, progress=False)
        if isinstance(download_data, pd.DataFrame) and "Close" in download_data:
            data = download_data["Close"]
        else:
            data = download_data
        if isinstance(data, pd.Series):
            data = data.to_frame(name=tickers[0])
        data = data.dropna(how="all")
    except Exception as e:
        print(f"Error loading price history: {e}")
        data = pd.DataFrame()

    if data.empty or len(data) < 2:
        empty_fig = go.Figure().update_layout(title="Unable to load stock price data.")
        return empty_fig, empty_fig, "-", "-", pd.DataFrame()

    if data.index.tz is not None:
        data.index = data.index.tz_localize(None)

    valid_cols = [c for c in tickers if c in data.columns and data[c].dropna().shape[0] >= 2]
    if not valid_cols:
        empty_fig = go.Figure().update_layout(title="No valid stock price series found.")
        return empty_fig, empty_fig, "-", "-", pd.DataFrame()

    data = data[valid_cols]
    first_valid_prices = data.bfill().iloc[0]
    normalized = data.div(first_valid_prices)

    latest_norm = normalized.iloc[-1]
    returns_pct = (latest_norm - 1.0) * 100.0

    best_ticker = returns_pct.idxmax()
    best_return = returns_pct.max()

    worst_ticker = returns_pct.idxmin()
    worst_return = returns_pct.min()

    best_stock_text = f"{best_ticker} (+{best_return:.1f}%)" if best_return >= 0 else f"{best_ticker} ({best_return:.1f}%)"
    worst_stock_text = f"{worst_ticker} (+{worst_return:.1f}%)" if worst_return >= 0 else f"{worst_ticker} ({worst_return:.1f}%)"

    # 1. Normalized Price Chart
    norm_fig = go.Figure()
    colors = ["#2563EB", "#DC2626", "#10B981", "#F59E0B", "#8B5CF6", "#EC4899"]
    for idx, sym in enumerate(valid_cols):
        color = colors[idx % len(colors)]
        norm_fig.add_trace(
            go.Scatter(
                x=normalized.index,
                y=normalized[sym],
                mode="lines",
                name=sym,
                line=dict(width=2, color=color),
                hovertemplate=f"<b>{sym}</b>: %{{y:.2f}}x (%{{customdata:.1f}}%)<extra></extra>",
                customdata=(normalized[sym] - 1.0) * 100.0,
            )
        )

    norm_fig.add_hline(y=1.0, line_dash="dash", line_color="gray", annotation_text="Baseline (1.0x)")
    norm_fig.update_layout(
        title=f"Normalized Stock Price Evolution ({horizon_label}) - Base = 1.0",
        xaxis_title="Date",
        yaxis_title="Normalized Ratio (1.0 = Base)",
        hovermode="x unified",
        margin=dict(t=50, l=40, r=20, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )

    # 2. Individual stock vs Peer Average Grid
    num_stocks = len(valid_cols)
    if num_stocks >= 2:
        rows = (num_stocks + 1) // 2
        cols = 2
        subplot_titles = [f"{sym} vs Peer Average" for sym in valid_cols]
        grid_fig = make_subplots(rows=rows, cols=cols, subplot_titles=subplot_titles, vertical_spacing=0.12)

        for idx, sym in enumerate(valid_cols):
            r = (idx // 2) + 1
            c = (idx % 2) + 1

            peer_cols = [col for col in valid_cols if col != sym]
            peer_avg = normalized[peer_cols].mean(axis=1)

            # Stock line
            grid_fig.add_trace(
                go.Scatter(
                    x=normalized.index,
                    y=normalized[sym],
                    mode="lines",
                    name=sym,
                    line=dict(color="#DC2626", width=2),
                    showlegend=(idx == 0),
                ),
                row=r,
                col=c,
            )
            # Peer average line
            grid_fig.add_trace(
                go.Scatter(
                    x=peer_avg.index,
                    y=peer_avg,
                    mode="lines",
                    name="Peer Average",
                    line=dict(color="#6B7280", width=1.5, dash="dot"),
                    showlegend=(idx == 0),
                ),
                row=r,
                col=c,
            )

        grid_fig.update_layout(
            title="Individual Stocks vs Peer Average (Peer Average excludes target stock)",
            height=320 * rows,
            hovermode="x unified",
            margin=dict(t=60, l=30, r=20, b=30),
            legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="right", x=1),
        )
    else:
        grid_fig = go.Figure().update_layout(title="At least 2 peer tickers are required for comparison.")

    # 3. Raw Data
    raw_df = data.sort_index(ascending=False).round(2).reset_index()
    raw_df["Date"] = raw_df["Date"].dt.strftime("%Y-%m-%d")

    return norm_fig, grid_fig, best_stock_text, worst_stock_text, raw_df
