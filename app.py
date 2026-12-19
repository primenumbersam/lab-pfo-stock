import os
import importlib
import gradio as gr
import pandas as pd
from dotenv import load_dotenv

from data import pipeline

GLOSSARY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pages", "glossary.md")


def load_glossary_markdown():
    if os.path.exists(GLOSSARY_PATH):
        try:
            with open(GLOSSARY_PATH, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            return f"# Glossary\nError loading content: {e}"
    return "# Glossary\nContent unavailable."

p1 = importlib.import_module("pages.1_relative_valuation")
p2 = importlib.import_module("pages.2_absolute_valuation")
p3 = importlib.import_module("pages.3_analyst_optimism_bias")
p4 = importlib.import_module("pages.4_price_chart")

load_dotenv()

ALL_TICKERS = pipeline.get_all_tickers_list()
DEFAULT_TICKERS = pipeline.DEFAULT_TICKERS

theme = gr.themes.Monochrome()


def run_relative_pipeline(tickers, heat_metric):
    return p1.run_relative_pipeline(tickers, heat_metric)


def update_treemap_metric(heat_metric):
    return p1.update_treemap_metric(heat_metric)


def on_select_absolute_ticker(ticker):
    params = p2.get_default_dcf_inputs(ticker)
    metrics, sched_df, bridge_df, fig = p2.calculate_dcf(
        params["market_price"],
        params["shares"],
        params["net_debt"],
        params["wacc"],
        params["g"],
        params["fcf1"],
        params["fcf2"],
        params["fcf3"],
        params["fcf4"],
        params["fcf5"],
        params.get("pb_ratio", 0.0),
        params.get("actual_roe", 0.0),
    )
    return (
        params["market_price"],
        params["shares"],
        params["net_debt"],
        params["wacc"],
        params["g"],
        params["fcf1"],
        params["fcf2"],
        params["fcf3"],
        params["fcf4"],
        params["fcf5"],
        params.get("pb_ratio", 0.0),
        params.get("actual_roe", 0.0),
        metrics["market_price"],
        metrics["implied_price"],
        metrics["multiple"],
        metrics["verdict"],
        metrics["pb_ratio"],
        metrics["implied_roe"],
        metrics["actual_roe"],
        sched_df,
        bridge_df,
        fig,
    )


def recalculate_dcf_ui(mkt_px, shares, net_debt, wacc, g, f1, f2, f3, f4, f5, pb_val, roe_val):
    metrics, sched_df, bridge_df, fig = p2.calculate_dcf(
        float(mkt_px),
        float(shares),
        float(net_debt),
        float(wacc),
        float(g),
        float(f1),
        float(f2),
        float(f3),
        float(f4),
        float(f5),
        float(pb_val or 0.0),
        float(roe_val or 0.0),
    )
    return (
        metrics["market_price"],
        metrics["implied_price"],
        metrics["multiple"],
        metrics["verdict"],
        metrics["pb_ratio"],
        metrics["implied_roe"],
        metrics["actual_roe"],
        sched_df,
        bridge_df,
        fig,
    )


def run_analyst_pipeline(ticker, horizon_label, zigzag_threshold):
    return p3.analyze_analyst_targets(ticker, horizon_label, zigzag_threshold)


def run_price_chart_pipeline(tickers, horizon_label):
    return p4.build_price_comparison(tickers, horizon_label)


with gr.Blocks(title="US Stock Peer Valuation") as demo:
    gr.Markdown("# US Stock Peer Valuation")
    gr.Markdown(
        "Interactive dashboard for S&P 500 peer relative multiples, DCF intrinsic valuation, analyst optimism bias analysis, and stock price performance."
    )

    with gr.Tabs():
        # TAB 1: Relative Valuation
        with gr.Tab("1. Relative Valuation"):
            with gr.Row():
                with gr.Column(scale=4):
                    watchlist_selector = gr.Dropdown(
                        choices=ALL_TICKERS,
                        value=DEFAULT_TICKERS,
                        multiselect=True,
                        label="Watchlist Selection (Search US Large Caps, up to 6 tickers)",
                        info="Default: NVDA, MU, AMD, DELL, PLTR, NET",
                    )
                with gr.Column(scale=1):
                    fetch_btn = gr.Button("Fetch Data", variant="primary")

            gr.Markdown("### Snapshot Table (US Market Cap Ranking)")
            snapshot_table = gr.Dataframe(
                headers=["Ticker", "Name", "Sector", "Price_last", "Shares_outstanding", "Market Cap", "Rank"],
                label="Company Snapshots",
                interactive=False,
            )

            gr.Markdown("### Multiples Table (Valuation Multiples)")
            multiples_table = gr.Dataframe(
                headers=["Ticker", "Name", "P/E (Fwd)", "P/E", "P/S Ratio", "P/B Ratio", "P/FCF Ratio"],
                label="Peer Multiples",
                interactive=False,
            )

            gr.Markdown("### Return Heatmap (Treemap)")
            with gr.Row():
                heat_metric_selector = gr.Radio(
                    choices=["Price_1D", "Price_change_1W", "Price_change_1M", "Price_change_1Y"],
                    value="Price_1D",
                    label="Heatmap Metric (Return Horizon)",
                )
            treemap_plot = gr.Plot(label="Sector Treemap")

        # TAB 2: Absolute Valuation (DCF)
        with gr.Tab("2. Absolute Valuation (DCF)"):
            with gr.Row():
                dcf_ticker_selector = gr.Dropdown(
                    choices=DEFAULT_TICKERS,
                    value="NVDA",
                    label="Select Target Ticker (from Watchlist)",
                )
                load_dcf_defaults_btn = gr.Button("Load Financial Defaults", variant="secondary")

            with gr.Row():
                with gr.Column(scale=1):
                    gr.Markdown("#### Macro & Valuation Inputs")
                    dcf_wacc = gr.Slider(
                        minimum=5.0, maximum=16.0, value=9.5, step=0.1, label="WACC (Discount Rate %)"
                    )
                    dcf_g = gr.Slider(
                        minimum=0.5, maximum=4.0, value=2.5, step=0.1, label="Perpetual Growth (g %)"
                    )
                    dcf_net_debt = gr.Number(value=-23.6, label="Net Debt ($B, Total Debt - Cash)")
                    dcf_shares = gr.Number(value=24.15, label="Shares Outstanding (Billion)")
                    dcf_market_price = gr.Number(value=225.5, label="Current Market Price ($ USD)")
                    dcf_pb_val = gr.Number(value=5.0, visible=False)
                    dcf_roe_val = gr.Number(value=25.0, visible=False)

                with gr.Column(scale=1):
                    gr.Markdown("#### 5-Year FCF Projections ($B)")
                    dcf_fcf1 = gr.Number(value=46.8, label="Year 1 FCF ($B)")
                    dcf_fcf2 = gr.Number(value=52.4, label="Year 2 FCF ($B)")
                    dcf_fcf3 = gr.Number(value=58.7, label="Year 3 FCF ($B)")
                    dcf_fcf4 = gr.Number(value=64.4, label="Year 4 FCF ($B)")
                    dcf_fcf5 = gr.Number(value=69.0, label="Year 5 Terminal Base FCF ($B)")

            calc_dcf_btn = gr.Button("Calculate DCF Fair Value", variant="primary")

            gr.Markdown("### Valuation Results")
            with gr.Row():
                metric_market_px = gr.Textbox(label="Current Market Price", interactive=False)
                metric_implied_px = gr.Textbox(label="DCF Implied Fair Value", interactive=False)
                metric_multiple = gr.Textbox(label="Market / DCF Multiple", interactive=False)
                metric_verdict = gr.Textbox(label="Valuation Verdict", interactive=False)

            with gr.Row():
                metric_pb_ratio = gr.Textbox(label="Market P/B Ratio", interactive=False)
                metric_implied_roe = gr.Textbox(label="Gordon Implied ROE [g + P/B * (r - g)]", interactive=False)
                metric_actual_roe = gr.Textbox(label="Actual Trailing ROE (Company)", interactive=False)

            with gr.Row():
                with gr.Column(scale=1):
                    gr.Markdown("#### Value Bridge ($B)")
                    bridge_table = gr.Dataframe(interactive=False)
                with gr.Column(scale=1):
                    dcf_chart = gr.Plot(label="Current Price vs Implied Value")

            gr.Markdown("#### 5-Year Cash Flow Schedule")
            schedule_table = gr.Dataframe(interactive=False)

        # TAB 3: Analyst Optimism Bias
        with gr.Tab("3. Analyst Optimism Bias"):
            with gr.Row():
                analyst_ticker_selector = gr.Dropdown(
                    choices=DEFAULT_TICKERS,
                    value="NVDA",
                    label="Select Target Ticker (from Watchlist)",
                )
                analyst_horizon_selector = gr.Radio(
                    choices=[
                        "Same Day",
                        "1 Week",
                        "1 Month",
                        "3 Months",
                        "6 Months",
                    ],
                    value="3 Months",
                    label="Evaluation Horizon",
                )
                analyst_zigzag_slider = gr.Slider(
                    minimum=5.0,
                    maximum=20.0,
                    value=8.0,
                    step=1.0,
                    label="SPY ZigZag Threshold (%)",
                )
                analyst_run_btn = gr.Button("Run Analyst Analysis", variant="primary")

            gr.Markdown("### Time-series Price Target Scatter Plot")
            analyst_scatter_plot = gr.Plot(label="Target Price Scatter & Actual Stock Price")

            gr.Markdown("### Analyst Optimism Bias Contingency Table")
            gr.Markdown(
                "Conditional probability matrix cross-referencing ex-post SPY Bull/Bear regimes (ZigZag) and analyst target price accuracy."
            )
            optimism_table = gr.Dataframe(interactive=False)

            gr.Markdown("### Yearly Optimism Bias Breakdown")
            yearly_optimism_table = gr.Dataframe(interactive=False)

        # TAB 4: Price Chart
        with gr.Tab("4. Price Chart"):
            with gr.Row():
                price_horizon_selector = gr.Radio(
                    choices=["1 Month", "3 Months", "6 Months", "1 Year", "5 Years", "10 Years"],
                    value="6 Months",
                    label="Time Horizon",
                )
                price_run_btn = gr.Button("Update Price Chart", variant="primary")

            with gr.Row():
                best_stock_metric = gr.Textbox(label="Best Performing Stock", interactive=False)
                worst_stock_metric = gr.Textbox(label="Worst Performing Stock", interactive=False)

            gr.Markdown("### Normalized Price Evolution (Base = 1.0)")
            norm_price_plot = gr.Plot(label="Normalized Prices")

            gr.Markdown("### Individual Stocks vs Peer Average (Peer Average excludes target stock)")
            peer_grid_plot = gr.Plot(label="Peer Average Comparison Grid")

            gr.Markdown("### Raw Price Data")
            raw_price_table = gr.Dataframe(interactive=False)

        # TAB 5: Methodology & Glossary
        with gr.Tab("5. Glossary"):
            gr.Markdown(load_glossary_markdown())

    # Event Bindings
    fetch_btn.click(
        fn=run_relative_pipeline,
        inputs=[watchlist_selector, heat_metric_selector],
        outputs=[
            snapshot_table,
            multiples_table,
            treemap_plot,
            dcf_ticker_selector,
            analyst_ticker_selector,
        ],
    )

    heat_metric_selector.change(
        fn=update_treemap_metric,
        inputs=[heat_metric_selector],
        outputs=[treemap_plot],
    )

    dcf_outputs_all = [
        dcf_market_price,
        dcf_shares,
        dcf_net_debt,
        dcf_wacc,
        dcf_g,
        dcf_fcf1,
        dcf_fcf2,
        dcf_fcf3,
        dcf_fcf4,
        dcf_fcf5,
        dcf_pb_val,
        dcf_roe_val,
        metric_market_px,
        metric_implied_px,
        metric_multiple,
        metric_verdict,
        metric_pb_ratio,
        metric_implied_roe,
        metric_actual_roe,
        schedule_table,
        bridge_table,
        dcf_chart,
    ]

    dcf_recalc_inputs = [
        dcf_market_price,
        dcf_shares,
        dcf_net_debt,
        dcf_wacc,
        dcf_g,
        dcf_fcf1,
        dcf_fcf2,
        dcf_fcf3,
        dcf_fcf4,
        dcf_fcf5,
        dcf_pb_val,
        dcf_roe_val,
    ]

    dcf_recalc_outputs = [
        metric_market_px,
        metric_implied_px,
        metric_multiple,
        metric_verdict,
        metric_pb_ratio,
        metric_implied_roe,
        metric_actual_roe,
        schedule_table,
        bridge_table,
        dcf_chart,
    ]

    dcf_ticker_selector.change(
        fn=on_select_absolute_ticker,
        inputs=[dcf_ticker_selector],
        outputs=dcf_outputs_all,
    )

    load_dcf_defaults_btn.click(
        fn=on_select_absolute_ticker,
        inputs=[dcf_ticker_selector],
        outputs=dcf_outputs_all,
    )

    calc_dcf_btn.click(
        fn=recalculate_dcf_ui,
        inputs=dcf_recalc_inputs,
        outputs=dcf_recalc_outputs,
    )

    dcf_wacc.change(
        fn=recalculate_dcf_ui,
        inputs=dcf_recalc_inputs,
        outputs=dcf_recalc_outputs,
    )

    dcf_g.change(
        fn=recalculate_dcf_ui,
        inputs=dcf_recalc_inputs,
        outputs=dcf_recalc_outputs,
    )

    analyst_run_btn.click(
        fn=run_analyst_pipeline,
        inputs=[analyst_ticker_selector, analyst_horizon_selector, analyst_zigzag_slider],
        outputs=[analyst_scatter_plot, optimism_table, yearly_optimism_table],
    )

    analyst_ticker_selector.change(
        fn=run_analyst_pipeline,
        inputs=[analyst_ticker_selector, analyst_horizon_selector, analyst_zigzag_slider],
        outputs=[analyst_scatter_plot, optimism_table, yearly_optimism_table],
    )

    analyst_horizon_selector.change(
        fn=run_analyst_pipeline,
        inputs=[analyst_ticker_selector, analyst_horizon_selector, analyst_zigzag_slider],
        outputs=[analyst_scatter_plot, optimism_table, yearly_optimism_table],
    )

    analyst_zigzag_slider.change(
        fn=run_analyst_pipeline,
        inputs=[analyst_ticker_selector, analyst_horizon_selector, analyst_zigzag_slider],
        outputs=[analyst_scatter_plot, optimism_table, yearly_optimism_table],
    )

    price_run_btn.click(
        fn=run_price_chart_pipeline,
        inputs=[watchlist_selector, price_horizon_selector],
        outputs=[
            norm_price_plot,
            peer_grid_plot,
            best_stock_metric,
            worst_stock_metric,
            raw_price_table,
        ],
    )

    price_horizon_selector.change(
        fn=run_price_chart_pipeline,
        inputs=[watchlist_selector, price_horizon_selector],
        outputs=[
            norm_price_plot,
            peer_grid_plot,
            best_stock_metric,
            worst_stock_metric,
            raw_price_table,
        ],
    )

    # Initial dashboard auto-run
    demo.load(
        fn=run_relative_pipeline,
        inputs=[watchlist_selector, heat_metric_selector],
        outputs=[
            snapshot_table,
            multiples_table,
            treemap_plot,
            dcf_ticker_selector,
            analyst_ticker_selector,
        ],
    ).then(
        fn=on_select_absolute_ticker,
        inputs=[dcf_ticker_selector],
        outputs=dcf_outputs_all,
    ).then(
        fn=run_analyst_pipeline,
        inputs=[analyst_ticker_selector, analyst_horizon_selector, analyst_zigzag_slider],
        outputs=[analyst_scatter_plot, optimism_table, yearly_optimism_table],
    ).then(
        fn=run_price_chart_pipeline,
        inputs=[watchlist_selector, price_horizon_selector],
        outputs=[
            norm_price_plot,
            peer_grid_plot,
            best_stock_metric,
            worst_stock_metric,
            raw_price_table,
        ],
    )

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    demo.launch(server_name="0.0.0.0", server_port=port, theme=theme)
