import os
import sys
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
import yfinance as yf
from statsmodels.regression.linear_model import OLS
from statsmodels.tools import add_constant

warnings.filterwarnings("ignore")

CRYPTO10 = ["BTC-USD","ETH-USD","SOL-USD","BNB-USD","XRP-USD",
            "ADA-USD","DOGE-USD","AVAX-USD","LINK-USD","LTC-USD"]
STOCKS20 = ["SPY","QQQ","IWM","DIA","XLE","XLF","XLK",
            "AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA",
            "JPM","BAC","XOM","CVX","UNH","V"]
FX4      = ["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X"]
S5_UNIVERSE = CRYPTO10 + FX4 + ["SPY","QQQ","GLD"]
S6_UNIVERSE = STOCKS20 + CRYPTO10

COST_CRYPTO_HI = 0.0010
COST_CRYPTO_LO = 0.0002
COST_ETF_HI    = 0.0003
COST_ETF_LO    = 0.0001
EQUITY_START   = 10_000
BARS_PER_YEAR_1H  = 8760
BARS_PER_YEAR_4H  = 2190
BARS_PER_YEAR_DAY = 252


def download_1h(symbol):
    df = yf.download(symbol, period="730d", interval="1h", progress=False, auto_adjust=True)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    df = df[["open","high","low","close","volume"]].dropna()
    df.index = pd.to_datetime(df.index, utc=True)
    return df


def download_daily(symbol, years=12):
    df = yf.download(symbol, period=f"{years}y", interval="1d", progress=False, auto_adjust=True)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    df = df[["open","high","low","close","volume"]].dropna()
    df.index = pd.to_datetime(df.index, utc=True)
    return df


def resample_4h(df_1h):
    agg = {"open":"first","high":"max","low":"min","close":"last","volume":"sum"}
    df4 = df_1h.resample("4h", origin="epoch").agg(agg)
    counts = df_1h.resample("4h", origin="epoch")["close"].count()
    df4 = df4[counts >= 3].dropna()
    return df4


def load_data_1h(symbols):
    data = {}
    for sym in symbols:
        try:
            data[sym] = download_1h(sym)
        except Exception as e:
            print(f"  WARN 1h {sym}: {e}")
    return data


def load_data_daily(symbols, years=12):
    data = {}
    for sym in symbols:
        try:
            data[sym] = download_daily(sym, years=years)
        except Exception as e:
            print(f"  WARN daily {sym}: {e}")
    return data


def align_closes(data_dict, symbols):
    frames = {s: data_dict[s]["close"] for s in symbols if s in data_dict}
    df = pd.DataFrame(frames).sort_index().ffill().dropna(how="all")
    return df


def align_opens(data_dict, symbols):
    frames = {s: data_dict[s]["open"] for s in symbols if s in data_dict}
    df = pd.DataFrame(frames).sort_index().ffill().dropna(how="all")
    return df


def mean_pairwise_corr(returns_df):
    c = returns_df.dropna(how="all").corr()
    n = len(c)
    if n < 2:
        return 0.0
    upper = c.values[np.triu_indices(n, k=1)]
    return float(np.nanmean(upper))


def pooled_ac1_tstat(returns_df):
    log_ret = np.log1p(returns_df.dropna(how="all").fillna(0))
    basket_mean = log_ret.mean(axis=1)
    residuals = log_ret.subtract(basket_mean, axis=0).values
    pool_x, pool_y = [], []
    for j in range(residuals.shape[1]):
        col = residuals[:, j]
        col = col[~np.isnan(col)]
        if len(col) < 4:
            continue
        pool_x.append(col[:-1])
        pool_y.append(col[1:])
    if not pool_x:
        return 0.0
    px = np.concatenate(pool_x)
    py = np.concatenate(pool_y)
    rho = float(np.corrcoef(px, py)[0, 1])
    t = rho * np.sqrt(len(px) - 1)
    return float(t)


def rolling_ac1_tstat(log_returns, window=300):
    result = pd.Series(np.nan, index=log_returns.index)
    arr = log_returns.values
    for i in range(window, len(arr)):
        w = arr[i-window:i]
        w = w[~np.isnan(w)]
        if len(w) < 10:
            continue
        rho = float(np.corrcoef(w[:-1], w[1:])[0, 1])
        t = rho * np.sqrt(len(w) - 1)
        result.iloc[i] = t
    return result


def vol_pred_r2(returns_4h, ewma_lambda=0.94):
    r = np.array(returns_4h, dtype=float)
    r = r[~np.isnan(r)]
    if len(r) < 50:
        return {"vol_r2": np.nan, "ret_r2": np.nan}
    var_ewma = pd.Series(r**2).ewm(alpha=1-ewma_lambda, adjust=False).mean().values
    sigma_hat = np.sqrt(var_ewma * BARS_PER_YEAR_4H)
    horizon = 6
    realized_vol = np.array([np.std(r[i:i+horizon]) * np.sqrt(BARS_PER_YEAR_4H)
                              for i in range(len(r) - horizon)])
    realized_ret = np.array([r[i:i+horizon].sum() for i in range(len(r) - horizon)])
    sig = sigma_hat[:len(realized_vol)]
    def r2_ols(y, x):
        mask = ~(np.isnan(y) | np.isnan(x))
        if mask.sum() < 5:
            return np.nan
        xc = add_constant(x[mask])
        res = OLS(y[mask], xc).fit()
        return float(res.rsquared)
    return {"vol_r2": r2_ols(realized_vol, sig), "ret_r2": r2_ols(realized_ret, sig)}


def alpha_beta(strategy_returns, benchmark_returns, annualize_factor):
    df = pd.DataFrame({"s": strategy_returns, "b": benchmark_returns}).dropna()
    if len(df) < 20:
        return {"alpha": np.nan, "beta": np.nan, "alpha_tstat": np.nan, "beta_tstat": np.nan}
    x = add_constant(df["b"].values)
    res = OLS(df["s"].values, x).fit(cov_type="HAC", cov_kwds={"maxlags": 4})
    params = np.asarray(res.params)
    tvals  = np.asarray(res.tvalues)
    alpha_ann = float(params[0]) * annualize_factor
    t_alpha   = float(tvals[0])
    beta      = float(params[1])
    t_beta    = float(tvals[1])
    return {"alpha": round(alpha_ann, 4), "beta": round(beta, 4),
            "alpha_tstat": round(t_alpha, 2), "beta_tstat": round(t_beta, 2)}


def sharpe_se(sharpe, n_years):
    if n_years <= 0:
        return np.nan
    return float(np.sqrt((1 + 0.5 * sharpe**2) / n_years))


def fit_ar1(series):
    y = np.array(series[1:], dtype=float)
    x = add_constant(np.array(series[:-1], dtype=float))
    try:
        res = OLS(y, x).fit()
        params = np.asarray(res.params)
        return float(params[0]), float(params[1]), float(np.std(np.asarray(res.resid), ddof=2))
    except Exception:
        return 0.0, 1.0, 1.0


def calc_metrics(eq_series, bars_per_year, benchmark_eq=None, label=""):
    eq = eq_series.dropna()
    if len(eq) < 2:
        return {}
    returns = eq.pct_change().dropna()
    n_bars  = len(eq)
    n_years = n_bars / bars_per_year
    total_r = eq.iloc[-1] / eq.iloc[0] - 1
    cagr    = (1 + total_r)**(1/n_years) - 1 if n_years > 0 else 0.0
    ann     = np.sqrt(bars_per_year)
    sr      = float(returns.mean() / returns.std() * ann) if returns.std() > 0 else 0.0
    down    = returns[returns < 0].std()
    sortino = float(returns.mean() / down * ann) if down > 0 else 0.0
    roll_max = eq.cummax()
    dd       = (eq - roll_max) / roll_max
    max_dd   = float(dd.min())
    se_sr    = sharpe_se(sr, n_years)
    m = {
        "label": label,
        "cagr": round(cagr, 4),
        "sharpe": round(sr, 3),
        "sharpe_se": round(se_sr, 3),
        "sortino": round(sortino, 3),
        "max_drawdown": round(max_dd, 4),
        "n_bars": n_bars,
        "n_years": round(n_years, 2),
    }
    if benchmark_eq is not None:
        bench = benchmark_eq.reindex(eq.index).ffill().dropna()
        b_ret = bench.pct_change().dropna()
        s_ret = eq.pct_change().reindex(b_ret.index).dropna()
        ab = alpha_beta(s_ret.values, b_ret.values, bars_per_year)
        m.update(ab)
    return m


def save_equity_plot(eq_series, title, path, benchmark_eq=None):
    roll_max = eq_series.cummax()
    dd = (eq_series - roll_max) / roll_max * 100
    fig, axes = plt.subplots(2, 1, figsize=(12, 7), gridspec_kw={"height_ratios": [3,1]})
    axes[0].plot(eq_series.index, eq_series.values, linewidth=1.2, label="Strategy")
    if benchmark_eq is not None:
        bm = benchmark_eq.reindex(eq_series.index).ffill()
        bm = bm / bm.iloc[0] * eq_series.iloc[0]
        axes[0].plot(bm.index, bm.values, linewidth=1.0, alpha=0.6, linestyle="--", label="Buy & Hold")
        axes[0].legend(fontsize=9)
    axes[0].set_title(title, fontsize=11)
    axes[0].set_ylabel("Equity ($)")
    axes[0].grid(True, alpha=0.3)
    axes[1].fill_between(dd.index, dd.values, 0, alpha=0.6, color="red")
    axes[1].set_ylabel("Drawdown (%)")
    axes[1].grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(path, dpi=120)
    plt.close()


def plot_pair_matrix(all_metrics, path):
    rows = []
    for m in all_metrics:
        rows.append({"label": m.get("label",""), "sharpe": m.get("sharpe", np.nan),
                     "alpha": m.get("alpha", np.nan), "alpha_tstat": m.get("alpha_tstat", np.nan)})
    df = pd.DataFrame(rows).set_index("label")
    fig, axes = plt.subplots(1, 2, figsize=(max(10, len(df)*0.6+4), 5))
    for ax, col, title in zip(axes, ["sharpe","alpha"], ["Sharpe","Alpha (ann.)"]):
        pivot = df[[col]].T
        sns.heatmap(pivot, annot=True, fmt=".2f", cmap="RdYlGn", center=0,
                    ax=ax, linewidths=0.5, cbar=False)
        ax.set_title(title, fontsize=11)
    plt.tight_layout()
    plt.savefig(path, dpi=120)
    plt.close()


def plot_cost_sensitivity(metrics_pairs, path):
    labels, hi_vals, lo_vals = [], [], []
    for label, m_hi, m_lo in metrics_pairs:
        labels.append(label)
        hi_vals.append(m_hi.get("sharpe", np.nan))
        lo_vals.append(m_lo.get("sharpe", np.nan))
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(max(8, len(labels)*0.8+2), 5))
    ax.bar(x - 0.2, hi_vals, 0.35, label="High fee (taker)")
    ax.bar(x + 0.2, lo_vals, 0.35, label="Low fee (maker)")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=30, ha="right")
    ax.set_ylabel("Sharpe")
    ax.set_title("Cost Sensitivity: Sharpe at Two Fee Tiers")
    ax.legend()
    ax.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(path, dpi=120)
    plt.close()


def plot_gate_diagnostics(gate_records, path):
    if not gate_records:
        return
    labels = [g["label"] for g in gate_records]
    pcts   = [g.get("gate_pct", 0) for g in gate_records]
    fig, ax = plt.subplots(figsize=(max(8, len(labels)*0.7+2), 5))
    ax.bar(labels, pcts, color="steelblue")
    ax.axhline(30, color="orange", linestyle="--", linewidth=1, label="30% floor")
    ax.set_ylabel("Gate open (%)")
    ax.set_title("Gate Open % by Strategy/Symbol")
    ax.tick_params(axis="x", rotation=40)
    ax.legend()
    ax.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(path, dpi=120)
    plt.close()


def build_basket_benchmark(data_dict, symbols):
    closes = align_closes({s: {"close": data_dict[s]} for s in symbols if s in data_dict}, symbols)
    norm = closes.div(closes.iloc[0])
    eq = norm.mean(axis=1) * EQUITY_START
    return eq


def make_basket_benchmark_from_closes(closes_df):
    norm = closes_df.div(closes_df.iloc[0])
    return norm.mean(axis=1) * EQUITY_START


def xsec_weights_at_bar(log_rets_row, pct=0.20):
    valid = log_rets_row.dropna()
    n = len(valid)
    if n < 4:
        return pd.Series(0.0, index=log_rets_row.index)
    xs = valid - valid.mean()
    if xs.std() == 0:
        return pd.Series(0.0, index=log_rets_row.index)
    z = xs / xs.std()
    k = max(1, int(np.ceil(n * pct)))
    w = pd.Series(0.0, index=valid.index)
    w[z.nsmallest(k).index] = 1.0 / k
    w[z.nlargest(k).index]  = -1.0 / k
    result = pd.Series(0.0, index=log_rets_row.index)
    result[w.index] = w.values
    return result


def run_strategy4(closes_1h, opens_1h, symbols, h, k, cost, label, gate_window=500):
    avail = [s for s in symbols if s in closes_1h.columns]
    if len(avail) < 4:
        print(f"  {label}: not enough symbols")
        return None, None, {}

    closes = closes_1h[avail].sort_index()
    opens  = opens_1h[avail].reindex(closes.index).ffill()
    log_ret = np.log(closes / closes.shift(1))

    equity = EQUITY_START
    equity_curve = []
    rebalance_pnls = []
    gate_open_count = 0
    rebalance_count = 0
    prev_weights = pd.Series(0.0, index=avail)
    current_entry_prices = pd.Series(np.nan, index=avail)
    standdown_until = 0

    indices = closes.index
    rebalance_steps = list(range(max(gate_window, h), len(indices), k))

    for step_i, i in enumerate(rebalance_steps):
        ts = indices[i]
        equity_curve.append({"timestamp": ts, "equity": equity})

        window_ret = log_ret.iloc[max(0, i-gate_window):i]
        corr_ok = mean_pairwise_corr(window_ret) >= 0.3
        ac_ok   = pooled_ac1_tstat(window_ret) <= -2.0
        gate_open = corr_ok and ac_ok

        gate_open_count += int(gate_open)
        rebalance_count += 1

        if standdown_until > i:
            continue

        recent_20 = rebalance_pnls[-20:]
        if len(recent_20) == 20:
            arr = np.array(recent_20)
            z_pnl = (arr[-1] - arr.mean()) / (arr.std() + 1e-9)
            if z_pnl < -3:
                standdown_until = i + 100

        if not gate_open or standdown_until > i:
            prev_weights = pd.Series(0.0, index=avail)
            continue

        h_ret = log_ret.iloc[i-h:i].sum()
        weights = xsec_weights_at_bar(h_ret, pct=0.20)
        turnover = (weights - prev_weights).abs().sum()
        cost_drag = turnover * cost

        next_reb = i + k
        if next_reb < len(indices):
            entry_open = opens.iloc[i + 1] if i + 1 < len(indices) else closes.iloc[i]
            exit_open  = opens.iloc[next_reb] if next_reb < len(indices) else closes.iloc[next_reb - 1]
            hold_ret   = np.log(exit_open / entry_open).reindex(avail).fillna(0)
            pnl_pct    = float((weights * hold_ret).sum()) - cost_drag
            equity    *= (1 + pnl_pct)
            rebalance_pnls.append(pnl_pct)

        prev_weights = weights

    eq_s = pd.DataFrame(equity_curve).set_index("timestamp")["equity"] if equity_curve else pd.Series(dtype=float)
    gate_pct = (gate_open_count / rebalance_count * 100) if rebalance_count > 0 else 0.0
    gate_info = {"label": label, "gate_pct": round(gate_pct, 1),
                 "corr_gate_pct": None, "ac_gate_pct": None}
    return eq_s, rebalance_pnls, gate_info


def run_strategy4_daily(closes_daily, symbols, h=5, k=5, cost=COST_ETF_HI, label="S4_daily"):
    avail = [s for s in symbols if s in closes_daily.columns]
    if len(avail) < 4:
        return None, {}
    closes = closes_daily[avail].sort_index().dropna(how="all")
    log_ret = np.log(closes / closes.shift(1))
    gate_window = 252

    equity = EQUITY_START
    equity_curve = []
    prev_weights = pd.Series(0.0, index=avail)
    indices = closes.index
    rebalance_steps = list(range(max(gate_window, h), len(indices), k))
    gate_open_count = 0

    for i in rebalance_steps:
        ts = indices[i]
        equity_curve.append({"timestamp": ts, "equity": equity})
        window_ret = log_ret.iloc[max(0, i-gate_window):i]
        corr_ok = mean_pairwise_corr(window_ret) >= 0.3
        ac_ok   = pooled_ac1_tstat(window_ret) <= -2.0
        gate_open = corr_ok and ac_ok
        gate_open_count += int(gate_open)

        if not gate_open:
            prev_weights = pd.Series(0.0, index=avail)
            continue

        h_ret = log_ret.iloc[i-h:i].sum()
        weights = xsec_weights_at_bar(h_ret, pct=0.20)
        turnover = (weights - prev_weights).abs().sum()
        cost_drag = turnover * cost

        next_reb = i + k
        if next_reb < len(indices):
            hold_ret = np.log(closes.iloc[next_reb] / closes.iloc[i]).reindex(avail).fillna(0)
            pnl_pct = float((weights * hold_ret).sum()) - cost_drag
            equity *= (1 + pnl_pct)
        prev_weights = weights

    eq_s = pd.DataFrame(equity_curve).set_index("timestamp")["equity"] if equity_curve else pd.Series(dtype=float)
    gate_pct = gate_open_count / len(rebalance_steps) * 100 if rebalance_steps else 0
    return eq_s, {"label": label, "gate_pct": round(gate_pct, 1)}


def run_strategy5(closes_4h, opens_4h, symbols, cost, label,
                  lookback=180, sigma_target=0.10, lev_cap=3.0, ewma_lam=0.94):
    avail = [s for s in symbols if s in closes_4h.columns]
    if not avail:
        return None, []

    closes = closes_4h[avail].sort_index()
    log_ret = np.log(closes / closes.shift(1))

    var_ewma = log_ret.ewm(alpha=1-ewma_lam, adjust=False).mean()**2 + \
               (log_ret - log_ret.ewm(alpha=1-ewma_lam, adjust=False).mean())**2 * (1-ewma_lam)
    var_ewma = (log_ret**2).ewm(alpha=1-ewma_lam, adjust=False).mean()
    sigma_hat = np.sqrt(var_ewma * BARS_PER_YEAR_4H).replace(0, np.nan)

    signals = np.sign(closes.pct_change(lookback))
    raw_w = signals.multiply(sigma_target / sigma_hat).clip(-lev_cap, lev_cap)
    total_risk = raw_w.abs().sum(axis=1).replace(0, np.nan)
    weights = raw_w.div(total_risk, axis=0) * sigma_target

    equity = EQUITY_START
    equity_curve = []
    prev_w = pd.Series(0.0, index=avail)
    indices = closes.index

    for i in range(lookback + 1, len(indices)):
        ts = indices[i]
        equity_curve.append({"timestamp": ts, "equity": equity})
        w = weights.iloc[i].fillna(0)
        bar_ret = log_ret.iloc[i].reindex(avail).fillna(0)
        turnover = (w - prev_w).abs().sum()
        pnl = float((w * bar_ret).sum()) - turnover * cost
        equity *= (1 + pnl)
        prev_w = w

    eq_s = pd.DataFrame(equity_curve).set_index("timestamp")["equity"] if equity_curve else pd.Series(dtype=float)

    vp_records = []
    for sym in avail[:5]:
        vp = vol_pred_r2(log_ret[sym].dropna().values)
        vp_records.append({"sym": sym, **vp})

    return eq_s, vp_records


def run_strategy5_daily(closes_daily, symbols, cost=COST_ETF_HI, label="S5_daily",
                        lookback=60, sigma_target=0.10, lev_cap=3.0, ewma_lam=0.94):
    avail = [s for s in symbols if s in closes_daily.columns]
    if not avail:
        return None

    closes = closes_daily[avail].sort_index().dropna(how="all")
    log_ret = np.log(closes / closes.shift(1))
    var_ewma = (log_ret**2).ewm(alpha=1-ewma_lam, adjust=False).mean()
    sigma_hat = np.sqrt(var_ewma * BARS_PER_YEAR_DAY).replace(0, np.nan)
    signals = np.sign(closes.pct_change(lookback))
    raw_w = signals.multiply(sigma_target / sigma_hat).clip(-lev_cap, lev_cap)
    total_risk = raw_w.abs().sum(axis=1).replace(0, np.nan)
    weights = raw_w.div(total_risk, axis=0) * sigma_target

    equity = EQUITY_START
    equity_curve = []
    prev_w = pd.Series(0.0, index=avail)
    indices = closes.index

    for i in range(lookback + 1, len(indices)):
        ts = indices[i]
        equity_curve.append({"timestamp": ts, "equity": equity})
        w = weights.iloc[i].fillna(0)
        bar_ret = log_ret.iloc[i].reindex(avail).fillna(0)
        turnover = (w - prev_w).abs().sum()
        pnl = float((w * bar_ret).sum()) - turnover * cost
        equity *= (1 + pnl)
        prev_w = w

    return pd.DataFrame(equity_curve).set_index("timestamp")["equity"] if equity_curve else pd.Series(dtype=float)


def compute_pullback_signals(df_1h, is_crypto=False, ema_period=200, ac_window=300, z6_thresh=-1.5):
    close = df_1h["close"]
    log_ret = np.log(close / close.shift(1))

    ema200 = close.ewm(span=ema_period, adjust=False).mean()
    ret200 = np.log(close / close.shift(ema_period))
    trend_gate = (close > ema200) & (ret200 > 0)

    ac1_t = rolling_ac1_tstat(log_ret, window=ac_window)
    ac_gate_long  = ac1_t <= -1.64
    ac_gate_short = ac1_t <= -1.64

    sigma1 = log_ret.abs().ewm(span=20, adjust=False).mean()
    z6 = log_ret.rolling(6).sum() / (sigma1 * np.sqrt(6))

    tr = pd.concat([
        df_1h["high"] - df_1h["low"],
        (df_1h["high"] - close.shift(1)).abs(),
        (df_1h["low"]  - close.shift(1)).abs(),
    ], axis=1).max(axis=1)
    atr14 = tr.ewm(span=14, adjust=False).mean()

    long_signal  = trend_gate & ac_gate_long  & (z6 <= z6_thresh)
    short_signal = pd.Series(False, index=close.index)
    if is_crypto:
        downtrend_gate = (~trend_gate) & (ret200 < 0)
        short_signal = downtrend_gate & ac_gate_short & (z6 >= -z6_thresh)

    out = pd.DataFrame({
        "open": df_1h["open"],
        "close": close,
        "long_signal":  long_signal,
        "short_signal": short_signal,
        "z6": z6,
        "ac1_tstat": ac1_t,
        "trend_gate": trend_gate,
        "ac_gate": ac_gate_long,
        "atr": atr14,
        "prior5_high": close.shift(1).rolling(5).max(),
    }, index=df_1h.index)
    return out


def run_strategy6(data_1h, symbols, cost, label):
    all_signals = {}
    for sym in symbols:
        if sym not in data_1h:
            continue
        is_crypto = "USD" in sym and sym != "EURUSD=X"
        try:
            all_signals[sym] = compute_pullback_signals(data_1h[sym], is_crypto=is_crypto)
        except Exception as e:
            print(f"  WARN S6 signals {sym}: {e}")

    if not all_signals:
        return None, []

    all_times = sorted(set(ts for sig in all_signals.values() for ts in sig.index))
    equity = EQUITY_START
    equity_curve = []
    positions = {}
    trades = []
    max_positions = 8

    for ts in all_times:
        equity_curve.append({"timestamp": ts, "equity": equity})

        to_close = []
        for sym, pos in list(positions.items()):
            if sym not in all_signals or ts not in all_signals[sym].index:
                continue
            row = all_signals[sym].loc[ts]
            elapsed = pos["elapsed"]
            side = pos["side"]
            entry = pos["entry_price"]
            close_p = row["close"]
            prior5h = row["prior5_high"]
            atr = row["atr"]
            exit_reason = None

            if side == "long":
                if not pd.isna(prior5h) and close_p > prior5h:
                    exit_reason = "tp"
                elif close_p < entry - 2.5 * atr:
                    exit_reason = "stop"
                elif elapsed >= 24:
                    exit_reason = "time"
            else:
                if not pd.isna(prior5h) and close_p < (2*entry - prior5h):
                    exit_reason = "tp"
                elif close_p > entry + 2.5 * atr:
                    exit_reason = "stop"
                elif elapsed >= 24:
                    exit_reason = "time"

            positions[sym]["elapsed"] += 1

            if exit_reason:
                if side == "long":
                    pnl_pct = close_p / entry - 1 - 2 * cost
                else:
                    pnl_pct = entry / close_p - 1 - 2 * cost
                equity *= (1 + pnl_pct * pos["risk_frac"])
                trades.append({
                    "symbol": sym, "side": side,
                    "entry_time": pos["entry_time"], "exit_time": ts,
                    "entry_price": entry, "exit_price": close_p,
                    "pnl_pct": round(pnl_pct, 5), "exit_reason": exit_reason,
                    "z6": round(pos["z6"], 3), "ac1_tstat": round(pos["ac1_tstat"], 3),
                })
                to_close.append(sym)

        for sym in to_close:
            del positions[sym]

        candidates = []
        for sym, sig in all_signals.items():
            if sym in positions or ts not in sig.index:
                continue
            row = sig.loc[ts]
            if row["long_signal"] and not pd.isna(row["z6"]):
                candidates.append((sym, "long", row["z6"]))
            elif row["short_signal"] and not pd.isna(row["z6"]):
                candidates.append((sym, "short", row["z6"]))

        candidates.sort(key=lambda x: x[2])
        for sym, side, z6 in candidates:
            if len(positions) >= max_positions:
                break
            sig_df = all_signals[sym]
            next_times = [t for t in all_times if t > ts]
            if not next_times:
                continue
            next_ts = next_times[0]
            if next_ts not in sig_df.index:
                continue
            entry_price = sig_df.loc[next_ts, "open"]
            atr = sig_df.loc[ts, "atr"]
            if pd.isna(entry_price) or pd.isna(atr) or atr == 0:
                continue
            stop_dist = 2.5 * atr
            risk_frac = min(0.005 * equity / (stop_dist / entry_price * equity), 0.10)
            positions[sym] = {
                "side": side,
                "entry_time": ts,
                "entry_price": entry_price,
                "risk_frac": risk_frac,
                "elapsed": 0,
                "z6": z6,
                "ac1_tstat": float(sig_df.loc[ts, "ac1_tstat"]) if not pd.isna(sig_df.loc[ts, "ac1_tstat"]) else 0.0,
            }

    eq_s = pd.DataFrame(equity_curve).set_index("timestamp")["equity"] if equity_curve else pd.Series(dtype=float)
    trades_df = pd.DataFrame(trades) if trades else pd.DataFrame()

    gate_stats = []
    for sym, sig in all_signals.items():
        tg = float(sig["trend_gate"].mean() * 100)
        ag = float(sig["ac_gate"].mean() * 100)
        gate_stats.append({"label": f"S6/{sym[:6]}", "gate_pct": round(min(tg, ag), 1)})

    return eq_s, trades_df, gate_stats


def run_strategy6_daily(closes_daily, symbols, cost=COST_ETF_HI, label="S6_daily"):
    avail = [s for s in symbols if s in closes_daily.columns]
    if not avail:
        return None

    closes = closes_daily[avail].sort_index().dropna(how="all")
    equity = EQUITY_START
    equity_curve = []
    positions = {}
    trades = []

    def rsi(series, n=2):
        delta = series.diff()
        gain = delta.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
        rs = gain / loss.replace(0, np.nan)
        return 100 - 100 / (1 + rs)

    sma200 = closes.rolling(200).mean()
    ret200 = np.log(closes / closes.shift(200))
    rsi2   = closes.apply(lambda c: rsi(c, 2))

    indices = closes.index
    for i in range(210, len(indices)):
        ts = indices[i]
        equity_curve.append({"timestamp": ts, "equity": equity})

        to_close = []
        for sym, pos in list(positions.items()):
            r2 = rsi2[sym].iloc[i]
            elapsed = pos["elapsed"]
            exit_reason = None
            if r2 >= 70:
                exit_reason = "tp_rsi"
            elif elapsed >= 10:
                exit_reason = "time"
            positions[sym]["elapsed"] += 1
            if exit_reason:
                exit_p = closes[sym].iloc[i]
                pnl_pct = exit_p / pos["entry_price"] - 1 - 2 * cost
                equity *= (1 + pnl_pct / max(1, len(positions)))
                trades.append({"symbol": sym, "pnl_pct": pnl_pct, "exit_reason": exit_reason})
                to_close.append(sym)
        for sym in to_close:
            del positions[sym]

        for sym in avail:
            if sym in positions:
                continue
            r2 = rsi2[sym].iloc[i]
            sm = sma200[sym].iloc[i]
            r200 = ret200[sym].iloc[i]
            if pd.isna(r2) or pd.isna(sm) or pd.isna(r200):
                continue
            if r2 <= 10 and closes[sym].iloc[i] > sm and r200 > 0:
                if i + 1 < len(indices):
                    entry_p = closes[sym].iloc[i+1]
                    positions[sym] = {"entry_price": entry_p, "elapsed": 0}

    eq_s = pd.DataFrame(equity_curve).set_index("timestamp")["equity"] if equity_curve else pd.Series(dtype=float)
    trades_df = pd.DataFrame(trades) if trades else pd.DataFrame()
    wr = (trades_df["pnl_pct"] > 0).mean() if len(trades_df) > 0 else 0.0
    return eq_s, trades_df, wr


def main():
    os.makedirs("results", exist_ok=True)

    all_1h_syms = list(dict.fromkeys(CRYPTO10 + STOCKS20 + FX4 + ["GLD"]))
    daily_syms  = list(dict.fromkeys(STOCKS20 + S5_UNIVERSE))

    print("Downloading 1h data...")
    raw_1h = load_data_1h(all_1h_syms)
    raw_4h = {s: resample_4h(df) for s, df in raw_1h.items()}

    print("Downloading daily data (12y)...")
    raw_daily = load_data_daily(daily_syms, years=12)

    closes_1h_all = pd.DataFrame({s: raw_1h[s]["close"] for s in raw_1h}).sort_index()
    opens_1h_all  = pd.DataFrame({s: raw_1h[s]["open"]  for s in raw_1h}).sort_index()
    closes_4h_all = pd.DataFrame({s: raw_4h[s]["close"] for s in raw_4h}).sort_index()
    opens_4h_all  = pd.DataFrame({s: raw_4h[s]["open"]  for s in raw_4h}).sort_index()
    closes_daily_all = pd.DataFrame({s: raw_daily[s]["close"] for s in raw_daily}).sort_index()

    all_metrics   = []
    cost_pairs    = []
    all_gate_info = []

    print("\n=== Strategy 4A: Cross-Sectional Reversion -- CRYPTO10, 1h ===")
    for cost_label, cost_val in [("hi", COST_CRYPTO_HI), ("lo", COST_CRYPTO_LO)]:
        eq, pnls, ginfo = run_strategy4(
            closes_1h_all, opens_1h_all, CRYPTO10,
            h=12, k=12, cost=cost_val, label=f"S4A_{cost_label}"
        )
        if eq is not None and len(eq) > 0:
            bm = make_basket_benchmark_from_closes(closes_1h_all[CRYPTO10].dropna(how="all"))
            m = calc_metrics(eq, BARS_PER_YEAR_1H, benchmark_eq=bm, label=f"S4A_{cost_label}")
            all_metrics.append(m)
            save_equity_plot(eq, f"S4A Crypto XSEC ({cost_label} fee)", f"results/s4a_crypto_{cost_label}_equity.png", benchmark_eq=bm)
            print(f"  [{cost_label}] sharpe={m.get('sharpe')} alpha={m.get('alpha')} a-t={m.get('alpha_tstat')} gate={ginfo.get('gate_pct')}%")
            if cost_label == "hi":
                m_hi_4a = m
                all_gate_info.append(ginfo)
            else:
                m_lo_4a = m
    if "m_hi_4a" in dir():
        cost_pairs.append(("S4A", m_hi_4a, m_lo_4a))

    print("\n=== Strategy 4B: Cross-Sectional Reversion -- STOCKS20, 1h ===")
    for cost_label, cost_val in [("hi", COST_ETF_HI), ("lo", COST_ETF_LO)]:
        eq, pnls, ginfo = run_strategy4(
            closes_1h_all, opens_1h_all, STOCKS20,
            h=7, k=7, cost=cost_val, label=f"S4B_{cost_label}"
        )
        if eq is not None and len(eq) > 0:
            bm = make_basket_benchmark_from_closes(closes_1h_all[STOCKS20].dropna(how="all"))
            m = calc_metrics(eq, BARS_PER_YEAR_1H, benchmark_eq=bm, label=f"S4B_{cost_label}")
            all_metrics.append(m)
            save_equity_plot(eq, f"S4B Stocks XSEC ({cost_label} fee)", f"results/s4b_stocks_{cost_label}_equity.png", benchmark_eq=bm)
            print(f"  [{cost_label}] sharpe={m.get('sharpe')} alpha={m.get('alpha')} a-t={m.get('alpha_tstat')} gate={ginfo.get('gate_pct')}%")
            if cost_label == "hi":
                m_hi_4b = m
                all_gate_info.append(ginfo)
            else:
                m_lo_4b = m
    if "m_hi_4b" in dir():
        cost_pairs.append(("S4B", m_hi_4b, m_lo_4b))

    print("\n=== Strategy 4 daily replica -- STOCKS20 ===")
    eq_d4, gd4 = run_strategy4_daily(
        closes_daily_all, [s for s in STOCKS20 if s in closes_daily_all.columns],
        label="S4_daily"
    )
    if eq_d4 is not None and len(eq_d4) > 0:
        m = calc_metrics(eq_d4, BARS_PER_YEAR_DAY, label="S4_daily_replica")
        all_metrics.append(m)
        save_equity_plot(eq_d4, "S4 Daily Replica STOCKS20", "results/s4_daily_replica_equity.png")
        print(f"  sharpe={m.get('sharpe')} gate={gd4.get('gate_pct')}%")
        if m.get("sharpe", 0) <= 0:
            print("  *** WARNING: S4 daily replica Sharpe <= 0 -- code may be wrong ***")

    print("\n=== Strategy 5: Vol-Targeted TSMOM -- 17 symbols, 4h ===")
    s5_avail = [s for s in S5_UNIVERSE if s in closes_4h_all.columns]
    for cost_label, cost_val in [("hi", COST_CRYPTO_HI), ("lo", COST_CRYPTO_LO)]:
        eq5, vp = run_strategy5(closes_4h_all, opens_4h_all, s5_avail, cost=cost_val, label=f"S5_{cost_label}")
        if eq5 is not None and len(eq5) > 0:
            bm5 = make_basket_benchmark_from_closes(closes_4h_all[s5_avail].dropna(how="all"))
            m5 = calc_metrics(eq5, BARS_PER_YEAR_4H, benchmark_eq=bm5, label=f"S5_{cost_label}")
            all_metrics.append(m5)
            save_equity_plot(eq5, f"S5 TSMOM ({cost_label} fee)", f"results/s5_{cost_label}_equity.png", benchmark_eq=bm5)
            print(f"  [{cost_label}] sharpe={m5.get('sharpe')} alpha={m5.get('alpha')} a-t={m5.get('alpha_tstat')}")
            if vp:
                avg_vol_r2 = np.nanmean([v.get("vol_r2", np.nan) for v in vp])
                avg_ret_r2 = np.nanmean([v.get("ret_r2", np.nan) for v in vp])
                print(f"    vol-pred R2={avg_vol_r2:.3f} (expect>0.3)  ret-pred R2={avg_ret_r2:.3f} (expect~=0)")
            if cost_label == "hi":
                m_hi_5 = m5
            else:
                m_lo_5 = m5
    if "m_hi_5" in dir():
        cost_pairs.append(("S5", m_hi_5, m_lo_5))

    print("\n=== Strategy 5 daily replica (2012-present) ===")
    s5_daily_avail = [s for s in S5_UNIVERSE if s in closes_daily_all.columns]
    eq5d = run_strategy5_daily(closes_daily_all, s5_daily_avail, label="S5_daily")
    if eq5d is not None and len(eq5d) > 0:
        bm5d = make_basket_benchmark_from_closes(closes_daily_all[s5_daily_avail].dropna(how="all"))
        m5d = calc_metrics(eq5d, BARS_PER_YEAR_DAY, benchmark_eq=bm5d, label="S5_daily_replica")
        all_metrics.append(m5d)
        save_equity_plot(eq5d, "S5 TSMOM Daily Replica 2012-present", "results/s5_daily_replica_equity.png", benchmark_eq=bm5d)
        print(f"  sharpe={m5d.get('sharpe')} alpha={m5d.get('alpha')} a-t={m5d.get('alpha_tstat')}")
        if m5d.get("alpha", 0) is not None and not np.isnan(m5d.get("alpha", np.nan)) and m5d.get("alpha", 0) < 0:
            print("  *** REJECT S5 intraday: daily replica alpha < 0 ***")

    print("\n=== Strategy 6: Pullback-in-Trend -- 30 symbols, 1h ===")
    s6_data = {s: raw_1h[s] for s in S6_UNIVERSE if s in raw_1h}
    for cost_label, cost_val in [("hi", COST_CRYPTO_HI), ("lo", COST_CRYPTO_LO)]:
        eq6, trd6, gs6 = run_strategy6(s6_data, list(s6_data.keys()), cost=cost_val, label=f"S6_{cost_label}")
        if eq6 is not None and len(eq6) > 0:
            m6 = calc_metrics(eq6, BARS_PER_YEAR_1H, label=f"S6_{cost_label}")
            all_metrics.append(m6)
            save_equity_plot(eq6, f"S6 Pullback-in-Trend ({cost_label} fee)", f"results/s6_{cost_label}_equity.png")
            n_tr = len(trd6) if trd6 is not None else 0
            wr6  = float((trd6["pnl_pct"] > 0).mean()) if n_tr > 0 else 0.0
            print(f"  [{cost_label}] trades={n_tr} win_rate={wr6:.2%} sharpe={m6.get('sharpe')} cagr={m6.get('cagr'):.1%}")
            if n_tr < 200:
                print(f"  *** WARNING: only {n_tr} trades (<200) -- check which gate is binding ***")
                if gs6:
                    min_gate = min(gs6, key=lambda x: x.get("gate_pct", 100))
                    print(f"      binding gate likely: {min_gate}")
            if cost_label == "hi":
                m_hi_6 = m6
                if gs6:
                    all_gate_info.extend(gs6[:5])
                if n_tr > 0:
                    trd6.to_csv("results/s6_trades.csv", index=False)
            else:
                m_lo_6 = m6
    if "m_hi_6" in dir():
        cost_pairs.append(("S6", m_hi_6, m_lo_6))

    print("\n=== Strategy 6 daily replica (RSI2-in-uptrend, 2005-present) ===")
    s6d_avail = [s for s in STOCKS20 if s in closes_daily_all.columns]
    if s6d_avail:
        eq6d_data = {s: raw_daily[s] for s in s6d_avail if s in raw_daily}
        eq6d, trd6d, wr6d = run_strategy6_daily(closes_daily_all, s6d_avail, label="S6_daily")
        if eq6d is not None and len(eq6d) > 0:
            m6d = calc_metrics(eq6d, BARS_PER_YEAR_DAY, label="S6_daily_replica")
            all_metrics.append(m6d)
            save_equity_plot(eq6d, "S6 RSI(2) Daily Replica STOCKS20 2005-present", "results/s6_daily_replica_equity.png")
            print(f"  win_rate={wr6d:.2%} sharpe={m6d.get('sharpe')} trades={len(trd6d)}")
            if wr6d < 0.60:
                print(f"  *** WARNING: S6 daily replica win rate {wr6d:.1%} < 60% -- expect >60% for RSI(2) effect ***")

    print("\nWriting outputs...")
    if all_metrics:
        pd.DataFrame(all_metrics).to_csv("results/metrics_summary.csv", index=False)
    if all_metrics:
        plot_pair_matrix(all_metrics, "results/pair_matrix.png")
    if cost_pairs:
        plot_cost_sensitivity(cost_pairs, "results/cost_sensitivity.png")
    if all_gate_info:
        plot_gate_diagnostics(all_gate_info, "results/gate_diagnostics.png")

    print("\nDone. Results in results/")


if __name__ == "__main__":
    main()
