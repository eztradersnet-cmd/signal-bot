"""Upgrade study: test each variant 2010-2026 with costs, judge by FTMO pass odds and drawdown,
then walk-forward (pick using past years only, trade the next year)."""
import sys, itertools
import numpy as np, pandas as pd
sys.path.insert(0, "."); sys.path.insert(0, "research")
from variants import prep, make, simulate
from ftmo_sim import monte_carlo

SPREAD = 1.2   # pips per round trip, incl. FTMO commission on a raw account (~0.6-0.7 pip) + slippage

def stats(t, risk=1.0, w=None):
    r = t.r * (w if w is not None else 1)
    eq = (r * risk).cumsum(); dd = (eq.cummax().clip(lower=0) - eq).max()
    yrs = (t.exit_time.iloc[-1] - t.entry_time.iloc[0]).days / 365.25
    return dict(trades=len(t), per_month=round(len(t) / yrs / 12, 1), win=round((t.r > 0).mean() * 100, 1),
                pf=round(t.r[t.r > 0].sum() / -t.r[t.r <= 0].sum(), 2), exp_R=round(r.mean(), 3),
                ret_yr=round(r.sum() * risk / yrs, 1), maxdd=round(dd, 1))

def ftmo(t, risk=1.0, w=None):
    tt = t.copy()
    if w is not None:
        tt["r"], tt["mae_r"] = tt.r * w, tt.mae_r * w
    mc = monte_carlo(tt, risk, sims=3000)
    tpm = len(t) / ((t.exit_time.iloc[-1] - t.entry_time.iloc[0]).days / 30.4)
    m = mc["median_trades_to_pass"]
    return dict(pass_pct=round(mc["pass_pct"], 1), months=round(m / tpm, 1) if m else None)

VARIANTS = {
    "A current bot (breakout50, TP 0.5R)": dict(entry="breakout50"),
    "B + EMA50/200 regime filter":          dict(entry="breakout50", regime="ema50_200"),
    "C breakout20, TP 1.5R (balanced)":     dict(entry="breakout20", rr=1.5),
    "D RSI+Bollinger dip in trend":         dict(entry="rsi_bb_dip", stop_atr=2.5, rr=0.5),
    "E RSI+Bollinger dip, TP 1R":           dict(entry="rsi_bb_dip", stop_atr=2.5, rr=1.0),
    "F pullback in trend":                  dict(entry="pullback", stop_atr=2.5, rr=0.5),
    "G pullback + EMA50/200":               dict(entry="pullback", regime="ema50_200", stop_atr=2.5, rr=0.5),
}

if __name__ == "__main__":
    df = prep(pd.read_csv("research/EURUSD_1h_2010_now.csv", index_col=0, parse_dates=True))
    rows, trades = [], {}
    for name, kw in VARIANTS.items():
        t = simulate(df, make(**kw), SPREAD); trades[name] = t
        rows.append(dict(variant=name, **stats(t), **ftmo(t)))
    # volatility targeting on the current bot: risk scaled by 1/(ATR vs its 1y median), capped 0.5-1.5x
    t = trades["A current bot (breakout50, TP 0.5R)"]
    w = (1 / t.atr_rel.fillna(1)).clip(0.5, 1.5)
    rows.append(dict(variant="H current bot + volatility sizing", **stats(t, w=w), **ftmo(t, w=w)))
    res = pd.DataFrame(rows).set_index("variant")
    pd.set_option("display.width", 200); print(res.to_string())
    pd.to_pickle(trades, "/tmp/trades.pkl")
    # per-year expectancy (R per trade) for each variant
    yr = pd.DataFrame({k[:1]: v.groupby(v.entry_time.dt.year).r.mean().round(3) for k, v in trades.items()})
    print("\nAverage R per trade by year (after costs):"); print(yr.to_string())
