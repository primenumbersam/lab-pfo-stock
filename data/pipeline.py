import os
import sqlite3
import requests
import pandas as pd
import numpy as np
import yfinance as yf
from dotenv import load_dotenv

load_dotenv()

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
os.makedirs(DATA_DIR, exist_ok=True)

SQLITE_PATH = os.path.join(DATA_DIR, "stocks.db")
DEFAULT_TICKERS = ["NVDA", "MU", "AMD", "DELL", "PLTR", "NET"]

TURSO_DATABASE_URL = os.environ.get("TURSO_DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "").strip()


class QueryResult:
    def __init__(self, columns, rows):
        self.columns = columns or []
        self.rows = rows or []

    def fetchall(self):
        return self.rows

    def df(self):
        if not self.columns:
            return pd.DataFrame()
        return pd.DataFrame(self.rows, columns=self.columns)


def _encode_turso_arg(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, (int, np.integer)):
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, (float, np.floating)):
        v = float(value)
        if np.isnan(v) or np.isinf(v):
            return {"type": "null"}
        return {"type": "float", "value": v}
    return {"type": "text", "value": str(value)}


def _decode_turso_cell(cell):
    ctype = cell.get("type")
    if ctype == "null":
        return None
    val = cell.get("value")
    if ctype == "integer":
        return int(val)
    if ctype == "float":
        return float(val)
    return val


class TursoConnection:
    """Minimal HTTP pipeline client for Turso (libSQL) using requests."""

    def __init__(self, url: str, token: str):
        base = url.replace("libsql://", "https://").rstrip("/")
        self.endpoint = f"{base}/v2/pipeline"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def _run_pipeline(self, stmts):
        reqs = [{"type": "execute", "stmt": s} for s in stmts]
        reqs.append({"type": "close"})
        resp = requests.post(
            self.endpoint,
            headers=self.headers,
            json={"requests": reqs},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        results = []
        for item in data.get("results", [])[: len(stmts)]:
            if item.get("type") == "error":
                msg = item.get("error", {}).get("message", "Unknown Turso error")
                raise RuntimeError(f"Turso SQL error: {msg}")
            res = item.get("response", {}).get("result", {})
            cols = [c.get("name") for c in res.get("cols", [])]
            rows = [
                tuple(_decode_turso_cell(cell) for cell in row)
                for row in res.get("rows", [])
            ]
            results.append(QueryResult(cols, rows))
        return results

    def execute(self, sql: str, params=None):
        stmt = {"sql": sql}
        if params is not None:
            stmt["args"] = [_encode_turso_arg(p) for p in params]
        return self._run_pipeline([stmt])[0]

    def executemany(self, sql: str, seq_of_params):
        stmts = []
        for params in seq_of_params:
            stmts.append(
                {
                    "sql": sql,
                    "args": [_encode_turso_arg(p) for p in params],
                }
            )
        if not stmts:
            return []
        # Send in batches to stay well within request size limits
        out = []
        for i in range(0, len(stmts), 200):
            out.extend(self._run_pipeline(stmts[i : i + 200]))
        return out

    def close(self):
        pass


class LocalSQLiteConnection:
    """Thin wrapper over stdlib sqlite3 matching the QueryResult interface."""

    def __init__(self, path: str):
        self.conn = sqlite3.connect(path)

    def execute(self, sql: str, params=None):
        cur = self.conn.execute(sql, params or ())
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchall() if cols else []
        self.conn.commit()
        return QueryResult(cols, rows)

    def executemany(self, sql: str, seq_of_params):
        rows = list(seq_of_params)
        if rows:
            self.conn.executemany(sql, rows)
            self.conn.commit()
        return []

    def close(self):
        self.conn.close()


def get_db_connection():
    url = os.environ.get("TURSO_DATABASE_URL", "").strip() or TURSO_DATABASE_URL
    token = os.environ.get("TURSO_AUTH_TOKEN", "").strip() or TURSO_AUTH_TOKEN
    if url and token:
        return TursoConnection(url, token)
    return LocalSQLiteConnection(SQLITE_PATH)


def ensure_tables(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS meta_state (
            key TEXT PRIMARY KEY,
            updated_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sp500_meta (
            ticker TEXT PRIMARY KEY,
            name TEXT,
            sector TEXT,
            rank INTEGER,
            weight REAL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS spy_history (
            date TEXT PRIMARY KEY,
            close REAL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stock_cache (
            ticker TEXT PRIMARY KEY,
            name TEXT,
            sector TEXT,
            rank INTEGER,
            price_last REAL,
            shares_out REAL,
            mkt_cap REAL,
            pe_ratio REAL,
            pe_fwd_ratio REAL,
            ps_ratio REAL,
            pb_ratio REAL,
            pfcf_ratio REAL,
            actual_roe REAL,
            p_1d REAL,
            p_1w REAL,
            p_1m REAL,
            p_1y REAL,
            updated_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS snapshot_latest (
            Ticker TEXT,
            Name TEXT,
            Sector TEXT,
            Price_last REAL,
            Shares_outstanding TEXT,
            "Market Cap" TEXT,
            Rank TEXT,
            _mkt_cap_num REAL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS multiples_latest (
            Ticker TEXT,
            Name TEXT,
            "P/E (Fwd)" TEXT,
            "P/E" TEXT,
            "P/S Ratio" TEXT,
            "P/B Ratio" TEXT,
            "P/FCF Ratio" TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS heat_latest (
            Ticker TEXT,
            Name TEXT,
            Sector TEXT,
            Market_Cap REAL,
            Price_1D REAL,
            Price_change_1W REAL,
            Price_change_1M REAL,
            Price_change_1Y REAL
        )
        """
    )


def _is_fresh(conn, state_key: str, max_age_hours: float) -> bool:
    if max_age_hours <= 0:
        return False
    rows = conn.execute(
        "SELECT updated_at FROM meta_state WHERE key = ?",
        (state_key,),
    ).fetchall()
    if not rows or not rows[0][0]:
        return False
    try:
        updated_at = pd.Timestamp(rows[0][0])
        return (pd.Timestamp.now() - updated_at) < pd.Timedelta(hours=max_age_hours)
    except Exception:
        return False


def _set_updated_at(conn, state_key: str):
    now_str = pd.Timestamp.now().isoformat()
    conn.execute(
        "INSERT OR REPLACE INTO meta_state (key, updated_at) VALUES (?, ?)",
        (state_key, now_str),
    )


def init_sp500_metadata(max_age_hours=24):
    conn = get_db_connection()
    try:
        ensure_tables(conn)
        cached_meta_df = conn.execute(
            "SELECT ticker, name, sector, rank, weight FROM sp500_meta ORDER BY rank ASC"
        ).df()
        if not cached_meta_df.empty and _is_fresh(conn, "sp500_meta", max_age_hours):
            return cached_meta_df

        # Fetch US listed stocks ordered by market cap via yfinance screener
        rows = []
        seen = set()
        try:
            query = yf.EquityQuery(
                "and",
                [
                    yf.EquityQuery("eq", ["region", "us"]),
                    yf.EquityQuery("gte", ["intradaymarketcap", 10_000_000_000]),
                ],
            )
            for offset in (0, 250, 500):
                res = yf.screen(
                    query,
                    sortField="intradaymarketcap",
                    sortAsc=False,
                    size=250,
                    offset=offset,
                )
                quotes = res.get("quotes") or []
                if not quotes:
                    break
                for item in quotes:
                    sym = str(item.get("symbol") or "").strip().upper()
                    if not sym or sym in seen:
                        continue
                    seen.add(sym)
                    rows.append(
                        {
                            "ticker": sym,
                            "name": str(item.get("shortName") or item.get("longName") or sym),
                            "sector": str(item.get("sector") or ""),
                            "mkt_cap": float(item.get("marketCap") or 0.0),
                        }
                    )
        except Exception as e:
            print(f"Notice: yfinance screener exception: {e}")

        if rows:
            sp_df = pd.DataFrame(rows)
            sp_df = sp_df.sort_values("mkt_cap", ascending=False).reset_index(drop=True)
            sp_df["rank"] = sp_df.index + 1
            total_mkt_cap = float(sp_df["mkt_cap"].sum())
            sp_df["weight"] = (
                (sp_df["mkt_cap"] / total_mkt_cap * 100.0) if total_mkt_cap > 0 else 0.0
            )
            sp_df = sp_df[["ticker", "name", "sector", "rank", "weight"]]
        elif not cached_meta_df.empty:
            return cached_meta_df
        else:
            sp_df = pd.DataFrame(
                [
                    {"ticker": "NVDA", "name": "NVIDIA Corp", "sector": "Technology", "rank": 1, "weight": 0.0},
                    {"ticker": "AAPL", "name": "Apple Inc", "sector": "Technology", "rank": 2, "weight": 0.0},
                    {"ticker": "MSFT", "name": "Microsoft Corp", "sector": "Technology", "rank": 3, "weight": 0.0},
                    {"ticker": "AMZN", "name": "Amazon.com Inc", "sector": "Consumer Cyclical", "rank": 4, "weight": 0.0},
                    {"ticker": "GOOGL", "name": "Alphabet Inc", "sector": "Communication Services", "rank": 5, "weight": 0.0},
                    {"ticker": "AVGO", "name": "Broadcom Inc", "sector": "Technology", "rank": 6, "weight": 0.0},
                    {"ticker": "GOOG", "name": "Alphabet Inc", "sector": "Communication Services", "rank": 7, "weight": 0.0},
                    {"ticker": "META", "name": "Meta Platforms", "sector": "Communication Services", "rank": 8, "weight": 0.0},
                    {"ticker": "MU", "name": "Micron Technology", "sector": "Technology", "rank": 9, "weight": 0.0},
                    {"ticker": "TSLA", "name": "Tesla Inc", "sector": "Consumer Cyclical", "rank": 10, "weight": 0.0},
                    {"ticker": "AMD", "name": "Advanced Micro Devices", "sector": "Technology", "rank": 11, "weight": 0.0},
                    {"ticker": "PLTR", "name": "Palantir Technologies", "sector": "Technology", "rank": 22, "weight": 0.0},
                    {"ticker": "DELL", "name": "Dell Technologies", "sector": "Technology", "rank": 72, "weight": 0.0},
                ]
            )

        # Append default tickers if missing from screener results
        max_rank = int(sp_df["rank"].max()) if not sp_df.empty else 750
        for extra in DEFAULT_TICKERS:
            if extra not in sp_df["ticker"].values:
                max_rank += 1
                extra_row = pd.DataFrame(
                    [
                        {
                            "ticker": extra,
                            "name": f"{extra} Inc",
                            "sector": "",
                            "rank": max_rank,
                            "weight": 0.0,
                        }
                    ]
                )
                sp_df = pd.concat([sp_df, extra_row], ignore_index=True)

        conn.execute("DELETE FROM sp500_meta")
        conn.executemany(
            "INSERT OR REPLACE INTO sp500_meta (ticker, name, sector, rank, weight) VALUES (?, ?, ?, ?, ?)",
            [
                (r["ticker"], r["name"], r["sector"], int(r["rank"]), float(r["weight"]))
                for _, r in sp_df.iterrows()
            ],
        )
        _set_updated_at(conn, "sp500_meta")
        return sp_df
    finally:
        conn.close()


def get_all_tickers_list():
    df = init_sp500_metadata()
    return sorted(df["ticker"].tolist())


def get_spy_history(period="10y", max_age_hours=24):
    conn = get_db_connection()
    try:
        ensure_tables(conn)
        cached_df = conn.execute(
            "SELECT date, close FROM spy_history ORDER BY date ASC"
        ).df()
        if not cached_df.empty and _is_fresh(conn, "spy_history", max_age_hours):
            cached_df["date"] = pd.to_datetime(cached_df["date"])
            return cached_df

        try:
            hist = yf.Ticker("SPY").history(period=period)
            if hist is not None and not hist.empty:
                if hist.index.tz is not None:
                    hist.index = hist.index.tz_localize(None)
                df = hist[["Close"]].dropna().reset_index()
                df.columns = ["date", "close"]
                df["date"] = pd.to_datetime(df["date"])
                df = df.sort_values("date").reset_index(drop=True)

                conn.execute("DELETE FROM spy_history")
                conn.executemany(
                    "INSERT OR REPLACE INTO spy_history (date, close) VALUES (?, ?)",
                    [
                        (r["date"].strftime("%Y-%m-%d"), float(r["close"]))
                        for _, r in df.iterrows()
                    ],
                )
                _set_updated_at(conn, "spy_history")
                return df
        except Exception as e:
            print(f"Failed to fetch SPY history: {e}")

        if not cached_df.empty:
            cached_df["date"] = pd.to_datetime(cached_df["date"])
            return cached_df
        return pd.DataFrame(columns=["date", "close"])
    finally:
        conn.close()


def fetch_watchlist_data(tickers, max_cache_age_hours=4):
    tickers = [t.strip().upper() for t in tickers if t.strip()][:6]
    if not tickers:
        tickers = DEFAULT_TICKERS

    init_sp500_metadata()
    conn = get_db_connection()
    try:
        ensure_tables(conn)

        meta_df = conn.execute("SELECT ticker, name, sector, rank FROM sp500_meta").df()
        meta_dict = meta_df.set_index("ticker").to_dict("index")

        # Incremental update: check which tickers are still fresh in cache
        placeholders = ",".join(["?" for _ in tickers])
        cached_df = conn.execute(
            f"SELECT * FROM stock_cache WHERE ticker IN ({placeholders})",
            tuple(tickers),
        ).df()

        cutoff = pd.Timestamp.now() - pd.Timedelta(hours=max_cache_age_hours)
        fresh_cached_tickers = set()
        if not cached_df.empty and max_cache_age_hours > 0:
            for _, row in cached_df.iterrows():
                ts_val = row.get("updated_at")
                if not ts_val:
                    continue
                try:
                    if pd.Timestamp(ts_val) >= cutoff:
                        fresh_cached_tickers.add(row["ticker"])
                except Exception:
                    pass

        missing_tickers = [t for t in tickers if t not in fresh_cached_tickers]

        if missing_tickers:
            now_str = pd.Timestamp.now().isoformat()
            upsert_rows = []
            for sym in missing_tickers:
                name = meta_dict.get(sym, {}).get("name", sym)
                sector = meta_dict.get(sym, {}).get("sector") or "Unknown"
                sp_rank = meta_dict.get(sym, {}).get("rank", 999)

                price_last = 0.0
                shares_out = 0.0
                mkt_cap = 0.0
                pe_ratio = None
                pe_fwd_ratio = None
                ps_ratio = None
                pb_ratio = None
                pfcf_ratio = None
                actual_roe = None
                p_1d, p_1w, p_1m, p_1y = 0.0, 0.0, 0.0, 0.0

                try:
                    tk = yf.Ticker(sym)
                    info = tk.info or {}

                    name = info.get("shortName") or info.get("longName") or name
                    sector = info.get("sector") or sector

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

                    raw_pe = info.get("trailingPE")
                    pe_ratio = float(raw_pe) if raw_pe is not None else None

                    raw_pe_fwd = info.get("forwardPE")
                    pe_fwd_ratio = float(raw_pe_fwd) if raw_pe_fwd is not None else None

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

                upsert_rows.append(
                    (
                        sym,
                        name,
                        sector,
                        int(sp_rank),
                        round(price_last, 2),
                        shares_out,
                        mkt_cap,
                        pe_ratio,
                        pe_fwd_ratio,
                        ps_ratio,
                        pb_ratio,
                        pfcf_ratio,
                        actual_roe,
                        round(p_1d, 2),
                        round(p_1w, 2),
                        round(p_1m, 2),
                        round(p_1y, 2),
                        now_str,
                    )
                )

            conn.executemany(
                """
                INSERT OR REPLACE INTO stock_cache (
                    ticker, name, sector, rank, price_last, shares_out, mkt_cap,
                    pe_ratio, pe_fwd_ratio, ps_ratio, pb_ratio, pfcf_ratio,
                    actual_roe, p_1d, p_1w, p_1m, p_1y, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                upsert_rows,
            )

        final_cache_df = conn.execute(
            f"SELECT * FROM stock_cache WHERE ticker IN ({placeholders})",
            tuple(tickers),
        ).df()
        cache_map = final_cache_df.set_index("ticker").to_dict("index") if not final_cache_df.empty else {}

        snapshot_records = []
        multiples_records = []
        heat_records = []

        for sym in tickers:
            item = cache_map.get(sym, {})
            name = item.get("name", meta_dict.get(sym, {}).get("name", sym))
            sector = item.get("sector") or meta_dict.get(sym, {}).get("sector") or "Unknown"
            sp_rank = meta_dict.get(sym, {}).get("rank", item.get("rank", 999))
            price_last = float(item.get("price_last") or 0.0)
            shares_out = float(item.get("shares_out") or 0.0)
            mkt_cap = float(item.get("mkt_cap") or 0.0)

            pe = item.get("pe_ratio")
            pe_fwd = item.get("pe_fwd_ratio")
            ps = item.get("ps_ratio")
            pb = item.get("pb_ratio")
            pfcf = item.get("pfcf_ratio")

            p_1d = float(item.get("p_1d") or 0.0)
            p_1w = float(item.get("p_1w") or 0.0)
            p_1m = float(item.get("p_1m") or 0.0)
            p_1y = float(item.get("p_1y") or 0.0)

            rank_display = f"{int(sp_rank)}" if sp_rank <= 750 else "750+"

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
                    "P/E (Fwd)": f"{pe_fwd:.2f}" if pe_fwd is not None and not pd.isna(pe_fwd) else "N/A",
                    "P/E": f"{pe:.2f}" if pe is not None and not pd.isna(pe) else "N/A",
                    "P/S Ratio": f"{ps:.2f}" if ps is not None and not pd.isna(ps) else "N/A",
                    "P/B Ratio": f"{pb:.2f}" if pb is not None and not pd.isna(pb) else "N/A",
                    "P/FCF Ratio": f"{pfcf:.2f}" if pfcf is not None and not pd.isna(pfcf) else "N/A",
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

        conn.execute("DELETE FROM snapshot_latest")
        conn.executemany(
            'INSERT INTO snapshot_latest (Ticker, Name, Sector, Price_last, Shares_outstanding, "Market Cap", Rank, _mkt_cap_num) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            [
                (
                    r["Ticker"],
                    r["Name"],
                    r["Sector"],
                    float(r["Price_last"]),
                    r["Shares_outstanding"],
                    r["Market Cap"],
                    r["Rank"],
                    float(r["_mkt_cap_num"]),
                )
                for r in snapshot_records
            ],
        )

        conn.execute("DELETE FROM multiples_latest")
        conn.executemany(
            'INSERT INTO multiples_latest (Ticker, Name, "P/E (Fwd)", "P/E", "P/S Ratio", "P/B Ratio", "P/FCF Ratio") VALUES (?, ?, ?, ?, ?, ?, ?)',
            [
                (
                    r["Ticker"],
                    r["Name"],
                    r["P/E (Fwd)"],
                    r["P/E"],
                    r["P/S Ratio"],
                    r["P/B Ratio"],
                    r["P/FCF Ratio"],
                )
                for r in multiples_records
            ],
        )

        conn.execute("DELETE FROM heat_latest")
        conn.executemany(
            "INSERT INTO heat_latest (Ticker, Name, Sector, Market_Cap, Price_1D, Price_change_1W, Price_change_1M, Price_change_1Y) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    r["Ticker"],
                    r["Name"],
                    r["Sector"],
                    float(r["Market_Cap"]),
                    float(r["Price_1D"]),
                    float(r["Price_change_1W"]),
                    float(r["Price_change_1M"]),
                    float(r["Price_change_1Y"]),
                )
                for r in heat_records
            ],
        )

        display_snapshot = snapshot_df.drop(columns=["_mkt_cap_num"])
        return display_snapshot, multiples_df, heat_df
    finally:
        conn.close()
