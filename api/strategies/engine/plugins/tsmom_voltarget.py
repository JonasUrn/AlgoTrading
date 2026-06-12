import numpy as np
import pandas as pd

from strategies.engine.base import BaseStrategy, StrategySignal

CRYPTO10 = ["BTC-USD", "ETH-USD", "SOL-USD", "BNB-USD", "XRP-USD",
            "ADA-USD", "DOGE-USD", "AVAX-USD", "LINK-USD", "LTC-USD"]
FX4 = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X"]
S5_UNIVERSE = CRYPTO10 + FX4 + ["SPY", "QQQ", "GLD"]

BARS_PER_YEAR_4H = 2190
LOOKBACK = 180
SIGMA_TARGET = 0.10
LEV_CAP = 3.0
EWMA_LAMBDA = 0.94


class VolTargetedTSMOM(BaseStrategy):
    key = "tsmom_voltarget"
    name = "Vol-Targeted Time-Series Momentum"
    description = "Sign of 30-day return, sized inversely to EWMA volatility, capped at 3x leverage, across crypto, FX and equity ETFs."
    universe = S5_UNIVERSE
    bar_interval = "4h"
    history_bars = LOOKBACK + 20

    def compute(self, data: dict[str, pd.DataFrame]) -> list[StrategySignal]:
        raw = {}
        for sym, df in data.items():
            if df is None or len(df) < LOOKBACK + 2:
                continue
            close = df["close"]
            log_ret = np.log(close / close.shift(1))
            var_ewma = (log_ret ** 2).ewm(alpha=1 - EWMA_LAMBDA, adjust=False).mean()
            sigma_hat = float(np.sqrt(var_ewma.iloc[-1] * BARS_PER_YEAR_4H))
            mom = float(close.iloc[-1] / close.iloc[-1 - LOOKBACK] - 1)
            direction = int(np.sign(mom))
            if sigma_hat <= 0:
                continue
            raw_w = direction * min(SIGMA_TARGET / sigma_hat, LEV_CAP)
            raw[sym] = {
                "direction": direction,
                "raw_w": raw_w,
                "sigma_hat": sigma_hat,
                "price": float(close.iloc[-1]),
                "bar_time": close.index[-1].to_pydatetime(),
            }

        total_risk = sum(abs(v["raw_w"]) for v in raw.values())
        signals: list[StrategySignal] = []
        for sym, v in raw.items():
            weight = (v["raw_w"] / total_risk * SIGMA_TARGET) if total_risk > 0 else 0.0
            signals.append(StrategySignal(
                symbol=sym,
                direction=v["direction"],
                weight=round(weight, 6),
                price=round(v["price"], 6),
                sigma_hat=round(v["sigma_hat"], 4),
                bar_time=v["bar_time"],
            ))
        return signals
