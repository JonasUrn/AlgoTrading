import logging

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)


def download_1h(symbol: str) -> pd.DataFrame:
    df = yf.download(symbol, period="730d", interval="1h", progress=False, auto_adjust=True)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    df = df[["open", "high", "low", "close", "volume"]].dropna()
    df.index = pd.to_datetime(df.index, utc=True)
    return df


def resample_4h(df_1h: pd.DataFrame) -> pd.DataFrame:
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    df4 = df_1h.resample("4h", origin="epoch").agg(agg)
    counts = df_1h.resample("4h", origin="epoch")["close"].count()
    return df4[counts >= 3].dropna()


def load(symbols: list[str], interval: str) -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    for sym in symbols:
        try:
            df1h = download_1h(sym)
            df = resample_4h(df1h) if interval == "4h" else df1h
            out[sym] = df
            logger.info("fetched %d bars for %s (%s)", len(df), sym, interval)
        except Exception as exc:
            logger.warning("download failed for %s: %s", sym, exc)
            continue
    return out
