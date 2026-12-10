import os
import io
import time
import requests
import pandas as pd
import numpy as np
import duckdb
import yfinance as yf
from dotenv import load_dotenv

load_dotenv()

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
os.makedirs(DATA_DIR, exist_ok=True)

PARQUET_META_PATH = os.path.join(DATA_DIR, "sp500_tickers.parquet")
PARQUET_CACHE_PATH = os.path.join(DATA_DIR, "stock_cache.parquet")
DUCKDB_PATH = os.path.join(DATA_DIR, "stocks.duckdb")
USREC_CSV_PATH = os.path.join(DATA_DIR, "usrec.csv")

DEFAULT_TICKERS = ["NVDA", "MU", "AMD", "DELL", "PLTR", "NET"]


def get_db_connection():
    return duckdb.connect(DUCKDB_PATH)


def init_sp500_metadata(max_age_hours=24):
    conn = get_db_connection()
    cached_meta_df = None
    if os.path.exists(PARQUET_META_PATH):
        try:
            cached_meta_df = pd.read_parquet(PARQUET_META_PATH)
            file_age_hours = (time.time() - os.path.getmtime(PARQUET_META_PATH)) / 3600.0
            if (
                not cached_meta_df.empty
                and "rank" in cached_meta_df.columns
                and file_age_hours < max_age_hours
            ):
                conn.execute("CREATE TABLE IF NOT EXISTS sp500_meta AS SELECT * FROM cached_meta_df")
                conn.close()
                return cached_meta_df
        except Exception:
            pass
    conn.close()

    headers = {"User-Agent": "Mozilla/5.0"}
    ssga_url = "https://www.ssga.com/us/en/intermediary/etfs/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx"
    wiki_url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"

    # 1. Fetch official SPY holdings from State Street Global Advisors (SSGA)
    ssga_df = None
    try:
        resp_ssga = requests.get(ssga_url, headers=headers, timeout=12)
        if resp_ssga.status_code == 200:
            raw_excel = pd.read_excel(io.BytesIO(resp_ssga.content), skiprows=4)
            raw_excel = raw_excel.dropna(subset=["Ticker"]).copy()
            raw_excel["ticker"] = (
                raw_excel["Ticker"]
                .astype(str)
                .str.strip()
                .str.replace(".", "-", regex=False)
            )
            raw_excel = raw_excel[
                ~raw_excel["ticker"].isin(["-", "nan", ""])
            ].reset_index(drop=True)
            raw_excel["rank"] = raw_excel.index + 1
            raw_excel["weight"] = raw_excel.get("Weight", 0.0)
            ssga_df = raw_excel[["ticker", "rank", "weight"]]
    except Exception as e:
        print(f"Notice: SSGA SPY download exception: {e}")

    # 2. Fetch GICS Sectors and company names from Wikipedia
    wiki_df = None
    try:
        resp_wiki = requests.get(wiki_url, headers=headers, timeout=10)
        tables = pd.read_html(io.StringIO(resp_wiki.text))
        raw_wiki = tables[0][["Symbol", "Security", "GICS Sector"]].rename(
            columns={"Symbol": "ticker", "Security": "name", "GICS Sector": "sector"}
        )
        raw_wiki["ticker"] = (
            raw_wiki["ticker"]
            .astype(str)
            .str.strip()
            .str.replace(".", "-", regex=False)
        )
        wiki_df = raw_wiki
    except Exception as e:
        print(f"Notice: Wikipedia S&P 500 download exception: {e}")

    # 3. Merge or fallback
    if ssga_df is not None and not ssga_df.empty:
        if wiki_df is not None and not wiki_df.empty:
            merged = pd.merge(ssga_df, wiki_df, on="ticker", how="left")
            merged["name"] = merged["name"].fillna(merged["ticker"])
            merged["sector"] = merged["sector"].fillna("Information Technology")
            sp_df = merged[["ticker", "name", "sector", "rank", "weight"]]
        else:
            ssga_df["name"] = ssga_df["ticker"]
            ssga_df["sector"] = "Information Technology"
            sp_df = ssga_df[["ticker", "name", "sector", "rank", "weight"]]
    elif wiki_df is not None and not wiki_df.empty:
        wiki_df["rank"] = range(1, len(wiki_df) + 1)
        wiki_df["weight"] = 0.0
        sp_df = wiki_df[["ticker", "name", "sector", "rank", "weight"]]
    elif cached_meta_df is not None and not cached_meta_df.empty and "rank" in cached_meta_df.columns:
        conn = get_db_connection()
        conn.execute("CREATE OR REPLACE TABLE sp500_meta AS SELECT * FROM cached_meta_df")
        conn.close()
        return cached_meta_df
    else:
        sp_df = pd.DataFrame(
            [
                {"ticker": "NVDA", "name": "NVIDIA Corp", "sector": "Information Technology", "rank": 1, "weight": 8.28},
                {"ticker": "AAPL", "name": "Apple Inc", "sector": "Information Technology", "rank": 2, "weight": 7.41},
                {"ticker": "MSFT", "name": "Microsoft Corp", "sector": "Information Technology", "rank": 3, "weight": 5.53},
                {"ticker": "AMZN", "name": "Amazon.com Inc", "sector": "Consumer Discretionary", "rank": 4, "weight": 3.74},
                {"ticker": "GOOGL", "name": "Alphabet Inc", "sector": "Communication Services", "rank": 5, "weight": 3.08},
                {"ticker": "AVGO", "name": "Broadcom Inc", "sector": "Information Technology", "rank": 6, "weight": 2.59},
                {"ticker": "GOOG", "name": "Alphabet Inc", "sector": "Communication Services", "rank": 7, "weight": 2.47},
                {"ticker": "META", "name": "Meta Platforms", "sector": "Communication Services", "rank": 8, "weight": 2.43},
                {"ticker": "MU", "name": "Micron Technology", "sector": "Information Technology", "rank": 9, "weight": 1.85},
                {"ticker": "TSLA", "name": "Tesla Inc", "sector": "Consumer Discretionary", "rank": 10, "weight": 1.60},
                {"ticker": "AMD", "name": "Advanced Micro Devices", "sector": "Information Technology", "rank": 11, "weight": 1.52},
                {"ticker": "PLTR", "name": "Palantir Technologies", "sector": "Information Technology", "rank": 22, "weight": 0.64},
                {"ticker": "DELL", "name": "Dell Technologies", "sector": "Information Technology", "rank": 72, "weight": 0.25},
            ]
        )

    # 4. Append default tickers if not in S&P 500 (e.g. NET)
    max_rank = int(sp_df["rank"].max()) if not sp_df.empty else 500
    for extra in DEFAULT_TICKERS:
        if extra not in sp_df["ticker"].values:
            max_rank += 1
            extra_row = pd.DataFrame(
                [
                    {
                        "ticker": extra,
                        "name": f"{extra} Inc",
                        "sector": "Information Technology",
                        "rank": max_rank,
                        "weight": 0.0,
                    }
                ]
            )
            sp_df = pd.concat([sp_df, extra_row], ignore_index=True)

    sp_df.to_parquet(PARQUET_META_PATH, index=False, compression="snappy")

    conn = get_db_connection()
    conn.execute("CREATE OR REPLACE TABLE sp500_meta AS SELECT * FROM sp_df")
    conn.close()
    return sp_df


def get_all_tickers_list():
    df = init_sp500_metadata()
    return sorted(df["ticker"].tolist())


def get_usrec_data():
    if os.path.exists(USREC_CSV_PATH):
        try:
            df = pd.read_csv(USREC_CSV_PATH)
            df["observation_date"] = pd.to_datetime(df["observation_date"])
            return df
        except Exception:
            pass

    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=USREC"
    try:
        resp = requests.get(url, timeout=10)
        df = pd.read_csv(io.StringIO(resp.text))
        df["observation_date"] = pd.to_datetime(df["observation_date"])
        df.to_csv(USREC_CSV_PATH, index=False)
        return df
    except Exception as e:
        print(f"Failed to fetch FRED USREC: {e}")
        dates = pd.date_range("2000-01-01", "2026-09-01", freq="MS")
        dummy_df = pd.DataFrame({"observation_date": dates, "USREC": 0})
        dummy_df.loc[dummy_df["observation_date"].between("2001-03-01", "2001-11-01"), "USREC"] = 1
        dummy_df.loc[dummy_df["observation_date"].between("2007-12-01", "2009-06-01"), "USREC"] = 1
        dummy_df.loc[dummy_df["observation_date"].between("2020-02-01", "2020-04-01"), "USREC"] = 1
        return dummy_df


def ensure_cache_table(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stock_cache (
            ticker VARCHAR PRIMARY KEY,
            name VARCHAR,
            sector VARCHAR,
            rank INTEGER,
            price_last DOUBLE,
            shares_out DOUBLE,
            mkt_cap DOUBLE,
            pe_ratio DOUBLE,
            ps_ratio DOUBLE,
            pb_ratio DOUBLE,
            pfcf_ratio DOUBLE,
            actual_roe DOUBLE,
            p_1d DOUBLE,
            p_1w DOUBLE,
            p_1m DOUBLE,
            p_1y DOUBLE,
            updated_at TIMESTAMP
        )
        """
    )
    if os.path.exists(PARQUET_CACHE_PATH):
        try:
            conn.execute(
                f"""
                INSERT OR IGNORE INTO stock_cache 
                SELECT * FROM read_parquet('{PARQUET_CACHE_PATH}')
                """
            )
        except Exception:
            pass


def fetch_watchlist_data(tickers, max_cache_age_hours=4):
    tickers = [t.strip().upper() for t in tickers if t.strip()][:6]
    if not tickers:
        tickers = DEFAULT_TICKERS

    init_sp500_metadata()
    conn = get_db_connection()
    ensure_cache_table(conn)

    meta_df = conn.execute("SELECT ticker, name, sector, rank FROM sp500_meta").df()
    meta_dict = meta_df.set_index("ticker").to_dict("index")

    # Incremental update: check which tickers are already fresh in DuckDB cache
    placeholders = ",".join([f"'{t}'" for t in tickers])
    cached_df = conn.execute(
        f"""
        SELECT * FROM stock_cache 
        WHERE ticker IN ({placeholders}) 
          AND updated_at >= NOW() - INTERVAL {max_cache_age_hours} HOUR
        """
    ).df()

    fresh_cached_tickers = set(cached_df["ticker"].tolist())
    missing_tickers = [t for t in tickers if t not in fresh_cached_tickers]

    # Fetch only missing or expired tickers
    new_cache_rows = []
    if missing_tickers:
        for sym in missing_tickers:
            name = meta_dict.get(sym, {}).get("name", sym)
            sector = meta_dict.get(sym, {}).get("sector", "Information Technology")
            sp_rank = meta_dict.get(sym, {}).get("rank", 999)

            price_last = 0.0
            shares_out = 0.0
            mkt_cap = 0.0
            pe_ratio = None
            ps_ratio = None
            pb_ratio = None
            pfcf_ratio = None
            actual_roe = None
            p_1d, p_1w, p_1m, p_1y = 0.0, 0.0, 0.0, 0.0

            try:
                tk = yf.Ticker(sym)
                info = tk.info or {}

                price_last = float(
                    info.get("currentPrice")
                    or info.get("regularMarketPrice")
                    or info.get("previousClose")
                    or 0.0
                )
                shares_out = float(info.get("sharesOutstanding") or 0.0)
                mkt_cap = float(
                    info.get("marketCap")
                    or (price_last * shares_out if price_last and shares_out else 0.0)
                )

                raw_pe = info.get("forwardPE") or info.get("trailingPE")
                pe_ratio = float(raw_pe) if raw_pe is not None else None

                raw_ps = info.get("priceToSalesTrailing12Months")
                ps_ratio = float(raw_ps) if raw_ps is not None else None

                raw_pb = info.get("priceToBook")
                pb_ratio = float(raw_pb) if raw_pb is not None else None

                raw_roe = info.get("returnOnEquity")
                actual_roe = float(raw_roe) * 100.0 if raw_roe is not None else None

                fcf = info.get("freeCashflow")
                if mkt_cap and fcf and fcf > 0:
                    pfcf_ratio = float(mkt_cap / fcf)

                hist = tk.history(period="1y")
                if hist is not None and len(hist) > 1:
                    closes = hist["Close"].dropna()
                    if len(closes) >= 2:
                        p_1d = float(((closes.iloc[-1] / closes.iloc[-2]) - 1.0) * 100.0)
                    if len(closes) >= 5:
                        p_1w = float(((closes.iloc[-1] / closes.iloc[-5]) - 1.0) * 100.0)
                    if len(closes) >= 21:
                        p_1m = float(((closes.iloc[-1] / closes.iloc[-21]) - 1.0) * 100.0)
                    if len(closes) >= 250:
                        p_1y = float(((closes.iloc[-1] / closes.iloc[0]) - 1.0) * 100.0)
                    if price_last == 0.0 and len(closes) > 0:
                        price_last = float(closes.iloc[-1])
            except Exception as ex:
                print(f"Notice: Error fetching incremental data for {sym}: {ex}")

            new_cache_rows.append(
                {
                    "ticker": sym,
                    "name": name,
                    "sector": sector,
                    "rank": int(sp_rank),
                    "price_last": round(price_last, 2),
                    "shares_out": shares_out,
                    "mkt_cap": mkt_cap,
                    "pe_ratio": pe_ratio,
                    "ps_ratio": ps_ratio,
                    "pb_ratio": pb_ratio,
                    "pfcf_ratio": pfcf_ratio,
                    "actual_roe": actual_roe,
                    "p_1d": round(p_1d, 2),
                    "p_1w": round(p_1w, 2),
                    "p_1m": round(p_1m, 2),
                    "p_1y": round(p_1y, 2),
                    "updated_at": pd.Timestamp.now(),
                }
            )

        if new_cache_rows:
            new_df = pd.DataFrame(new_cache_rows)
            # Upsert into DuckDB stock_cache
            for sym in missing_tickers:
                conn.execute(f"DELETE FROM stock_cache WHERE ticker = '{sym}'")
            conn.execute("INSERT INTO stock_cache SELECT * FROM new_df")
            # Persist cache to Parquet for cold start recovery
            conn.execute(
                f"COPY stock_cache TO '{PARQUET_CACHE_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD)"
            )

    # Retrieve all requested tickers in requested order
    final_cache_df = conn.execute(
        f"SELECT * FROM stock_cache WHERE ticker IN ({placeholders})"
    ).df()
    cache_map = final_cache_df.set_index("ticker").to_dict("index")

    snapshot_records = []
    multiples_records = []
    heat_records = []

    for sym in tickers:
        item = cache_map.get(sym, {})
        name = item.get("name", meta_dict.get(sym, {}).get("name", sym))
        sector = item.get("sector", meta_dict.get(sym, {}).get("sector", "Information Technology"))
        sp_rank = meta_dict.get(sym, {}).get("rank", item.get("rank", 999))
        price_last = float(item.get("price_last") or 0.0)
        shares_out = float(item.get("shares_out") or 0.0)
        mkt_cap = float(item.get("mkt_cap") or 0.0)

        pe = item.get("pe_ratio")
        ps = item.get("ps_ratio")
        pb = item.get("pb_ratio")
        pfcf = item.get("pfcf_ratio")

        p_1d = float(item.get("p_1d") or 0.0)
        p_1w = float(item.get("p_1w") or 0.0)
        p_1m = float(item.get("p_1m") or 0.0)
        p_1y = float(item.get("p_1y") or 0.0)

        rank_display = f"{int(sp_rank)}" if sp_rank <= 500 else "500+"

        snapshot_records.append(
            {
                "Ticker": sym,
                "Name": name,
                "Sector": sector,
                "Price_last": round(price_last, 2),
                "Shares_outstanding": f"{shares_out / 1e9:.2f}B"
                if shares_out >= 1e9
                else f"{shares_out / 1e6:.1f}M",
                "Market Cap": f"${mkt_cap / 1e12:.2f}T"
                if mkt_cap >= 1e12
                else f"${mkt_cap / 1e9:.2f}B",
                "Rank": rank_display,
                "_mkt_cap_num": mkt_cap,
            }
        )

        multiples_records.append(
            {
                "Ticker": sym,
                "Name": name,
                "P/E Ratio": f"{pe:.2f}" if pe is not None and not np.isnan(pe) else "N/A",
                "P/S Ratio": f"{ps:.2f}" if ps is not None and not np.isnan(ps) else "N/A",
                "P/B Ratio": f"{pb:.2f}" if pb is not None and not np.isnan(pb) else "N/A",
                "P/FCF Ratio": f"{pfcf:.2f}" if pfcf is not None and not np.isnan(pfcf) else "N/A",
            }
        )

        heat_records.append(
            {
                "Ticker": sym,
                "Name": name,
                "Sector": sector,
                "Market_Cap": mkt_cap if mkt_cap > 0 else 1e9,
                "Price_1D": round(p_1d, 2),
                "Price_change_1W": round(p_1w, 2),
                "Price_change_1M": round(p_1m, 2),
                "Price_change_1Y": round(p_1y, 2),
            }
        )

    snapshot_df = pd.DataFrame(snapshot_records)
    multiples_df = pd.DataFrame(multiples_records)
    heat_df = pd.DataFrame(heat_records)

    conn.execute("CREATE OR REPLACE TABLE snapshot_latest AS SELECT * FROM snapshot_df")
    conn.execute("CREATE OR REPLACE TABLE multiples_latest AS SELECT * FROM multiples_df")
    conn.execute("CREATE OR REPLACE TABLE heat_latest AS SELECT * FROM heat_df")

    snapshot_parquet = os.path.join(DATA_DIR, "snapshot_latest.parquet")
    conn.execute(
        f"COPY snapshot_latest TO '{snapshot_parquet}' (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    conn.close()

    display_snapshot = snapshot_df.drop(columns=["_mkt_cap_num"])
    return display_snapshot, multiples_df, heat_df
