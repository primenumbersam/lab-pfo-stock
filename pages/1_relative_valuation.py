import gradio as gr
import pandas as pd
import plotly.express as px
from data import pipeline

DEFAULT_TICKERS = pipeline.DEFAULT_TICKERS


def build_return_treemap(heat_df, heat_col="Price_1D"):
    if heat_df is None or heat_df.empty:
        return px.treemap(title="No data available.")

    heat_label_map = {
        "Price_1D": "1D Return (%)",
        "Price_change_1W": "1W Return (%)",
        "Price_change_1M": "1M Return (%)",
        "Price_change_1Y": "1Y Return (%)",
    }
    label_text = heat_label_map.get(heat_col, heat_col)

    fig = px.treemap(
        heat_df,
        path=["Sector", "Ticker"],
        values="Market_Cap",
        color=heat_col,
        color_continuous_scale="RdYlGn",
        color_continuous_midpoint=0.0,
        custom_data=[heat_col, "Name"],
        hover_data={
            "Name": True,
            heat_col: ":.2f%",
            "Market_Cap": False,
        },
        title=f"Return Treemap ({label_text}) - Grouped by Sector, Sized by Market Cap",
    )
    fig.update_layout(
        margin=dict(t=40, l=10, r=10, b=10),
        font=dict(family="sans-serif", size=13),
    )
    fig.data[0].texttemplate = "<b>%{label}</b><br>%{customdata[0]:+.2f}%"
    return fig


def run_relative_pipeline(tickers, heat_metric):
    tickers = tickers or DEFAULT_TICKERS
    tickers = tickers[:6]
    snapshot_df, multiples_df, heat_df = pipeline.fetch_watchlist_data(tickers)
    treemap_fig = build_return_treemap(heat_df, heat_metric)
    ticker_choices = gr.update(choices=tickers, value=tickers[0] if tickers else "NVDA")
    return snapshot_df, multiples_df, treemap_fig, ticker_choices, ticker_choices


def update_treemap_metric(heat_metric):
    conn = pipeline.get_db_connection()
    try:
        heat_df = conn.execute("SELECT * FROM heat_latest").df()
    except Exception:
        heat_df = pd.DataFrame()
    finally:
        conn.close()
    return build_return_treemap(heat_df, heat_metric)
