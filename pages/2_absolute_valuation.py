import pandas as pd
import numpy as np
import plotly.graph_objects as go
import yfinance as yf


def get_default_dcf_inputs(ticker: str):
    ticker = ticker.strip().upper()
    try:
        tk = yf.Ticker(ticker)
        info = tk.info or {}
        market_price = float(
            info.get("currentPrice")
            or info.get("regularMarketPrice")
            or info.get("previousClose")
            or 100.0
        )
        shares_raw = float(info.get("sharesOutstanding") or 1e9)
        shares_b = max(0.01, shares_raw / 1e9)

        total_debt = float(info.get("totalDebt") or 0.0)
        total_cash = float(info.get("totalCash") or 0.0)
        net_debt_b = (total_debt - total_cash) / 1e9

        firm_pe = float(info.get("forwardPE") or info.get("trailingPE") or 20.0)
        sector_pe = 22.0
        pb_ratio = float(info.get("priceToBook") or 0.0)
        actual_roe = float(info.get("returnOnEquity") or 0.0) * 100.0

        fcf_raw = info.get("freeCashflow")
        if fcf_raw and fcf_raw > 0:
            base_fcf_b = float(fcf_raw) / 1e9
        else:
            base_fcf_b = max(1.0, market_price * shares_b * 0.04)

        growth_rate = 0.12
        fcf1 = base_fcf_b * (1 + growth_rate)
        fcf2 = fcf1 * (1 + growth_rate)
        fcf3 = fcf2 * (1 + growth_rate)
        fcf4 = fcf3 * (1 + growth_rate * 0.8)
        fcf5 = fcf4 * (1 + growth_rate * 0.6)

        return {
            "ticker": ticker,
            "market_price": round(market_price, 2),
            "shares": round(shares_b, 2),
            "net_debt": round(net_debt_b, 2),
            "wacc": 9.5,
            "g": 2.5,
            "fcf1": round(fcf1, 1),
            "fcf2": round(fcf2, 1),
            "fcf3": round(fcf3, 1),
            "fcf4": round(fcf4, 1),
            "fcf5": round(fcf5, 1),
            "firm_pe": round(firm_pe, 1),
            "sector_pe": round(sector_pe, 1),
            "pb_ratio": round(pb_ratio, 2),
            "actual_roe": round(actual_roe, 1),
        }
    except Exception as e:
        print(f"Error loading DCF defaults for {ticker}: {e}")
        return {
            "ticker": ticker,
            "market_price": 100.0,
            "shares": 1.0,
            "net_debt": 10.0,
            "wacc": 9.5,
            "g": 2.5,
            "fcf1": 10.0,
            "fcf2": 12.0,
            "fcf3": 14.4,
            "fcf4": 16.5,
            "fcf5": 18.5,
            "firm_pe": 20.0,
            "sector_pe": 22.0,
            "pb_ratio": 5.0,
            "actual_roe": 25.0,
        }


def calculate_dcf(
    market_price: float,
    shares: float,
    net_debt: float,
    wacc: float,
    g: float,
    fcf1: float,
    fcf2: float,
    fcf3: float,
    fcf4: float,
    fcf5: float,
    pb_ratio: float = 0.0,
    actual_roe: float = 0.0,
):
    wacc_dec = max(0.01, wacc / 100.0)
    g_dec = min(wacc_dec - 0.001, g / 100.0)
    fcf_list = [fcf1, fcf2, fcf3, fcf4, fcf5]

    schedule = []
    sum_pv_fcf = 0.0
    for idx, fcf_val in enumerate(fcf_list):
        year = idx + 1
        df = 1.0 / ((1.0 + wacc_dec) ** year)
        pv = fcf_val * df
        sum_pv_fcf += pv
        schedule.append({
            "Year": f"Year {year}",
            "Projected FCF ($B)": f"${fcf_val:.1f}B",
            "Discount Factor": f"{df:.4f}",
            "Present Value ($B)": f"${pv:.1f}B",
        })

    terminal_value_nominal = (fcf5 * (1.0 + g_dec)) / max(0.001, (wacc_dec - g_dec))
    pv_terminal_value = terminal_value_nominal / ((1.0 + wacc_dec) ** 5)

    enterprise_value = sum_pv_fcf + pv_terminal_value
    equity_value = enterprise_value - net_debt
    shares_safe = max(0.001, shares)
    implied_price = max(0.0, equity_value / shares_safe)

    multiple = market_price / implied_price if implied_price > 0 else 0.0
    diff_pct = ((market_price / implied_price) - 1.0) * 100.0 if implied_price > 0 else 0.0

    if diff_pct > 0:
        verdict = f"Overvalued +{diff_pct:.1f}% ({multiple:.2f}x)"
    else:
        verdict = f"Undervalued {diff_pct:.1f}% ({multiple:.2f}x)"

    bridge_rows = [
        {"Item": "PV of 5-Year FCF", "Value ($B)": f"${sum_pv_fcf:.1f}B"},
        {"Item": "PV of Terminal Value", "Value ($B)": f"${pv_terminal_value:.1f}B"},
        {"Item": "Enterprise Value (EV)", "Value ($B)": f"${enterprise_value:.1f}B"},
        {"Item": "Net Debt (Debt - Cash)", "Value ($B)": f"{'-' if net_debt >= 0 else '+'}${abs(net_debt):.1f}B"},
        {"Item": "Equity Value", "Value ($B)": f"${equity_value:.1f}B"},
        {"Item": "Shares Outstanding", "Value ($B)": f"{shares_safe:.2f}B"},
        {"Item": "Implied Fair Value (Per Share)", "Value ($B)": f"${implied_price:.2f}"},
    ]

    schedule_df = pd.DataFrame(schedule)
    bridge_df = pd.DataFrame(bridge_rows)

    if pb_ratio > 0 and wacc > g:
        gordon_implied_roe = g + pb_ratio * (wacc - g)
        gordon_implied_roe_text = f"{gordon_implied_roe:.1f}%"
    elif pb_ratio > 0:
        gordon_implied_roe_text = "N/A (r <= g)"
    else:
        gordon_implied_roe_text = "N/A"

    pb_ratio_text = f"{pb_ratio:.2f}x" if pb_ratio > 0 else "N/A"
    actual_roe_text = f"{actual_roe:.1f}%" if actual_roe != 0.0 else "N/A"

    metrics_summary = {
        "market_price": f"${market_price:.2f}",
        "implied_price": f"${implied_price:.2f}",
        "multiple": f"{multiple:.2f}x",
        "verdict": verdict,
        "pb_ratio": pb_ratio_text,
        "implied_roe": gordon_implied_roe_text,
        "actual_roe": actual_roe_text,
    }

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Current Market Price",
            x=["Valuation Comparison"],
            y=[market_price],
            marker_color="#EF4444",
            text=[f"${market_price:.2f}"],
            textposition="auto",
        )
    )
    fig.add_trace(
        go.Bar(
            name="DCF Implied Fair Value",
            x=["Valuation Comparison"],
            y=[implied_price],
            marker_color="#10B981",
            text=[f"${implied_price:.2f}"],
            textposition="auto",
        )
    )
    fig.update_layout(
        title="Current Market Price vs DCF Implied Fair Value",
        barmode="group",
        yaxis_title="Price ($ USD)",
        margin=dict(t=40, l=40, r=20, b=30),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )

    return metrics_summary, schedule_df, bridge_df, fig
