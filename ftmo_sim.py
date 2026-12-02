"""FTMO 2-Step simulator for the bot's trades.

Rules modelled (FTMO 2-Step, checked Dec 2026):
  Phase 1: +10% target. Phase 2: +5% target. Both: min 4 trading days, no time limit,
  max daily loss 5% of initial capital (equity incl. open trades vs. balance at 00:00 CE(S)T),
  max loss 10% static (equity may never go below 90% of initial capital).
Approximations: one trade at a time; an open trade's worst floating loss (MAE) counts against
the day it was opened; days are UTC calendar days (close to CET; off by 1-2h).

Two views:
  1. Historical: run challenges back-to-back through the real trade sequence.
  2. Monte Carlo: reshuffle the historical trade results 10,000 times to estimate pass odds.
     This assumes future trades look like the past sample, which is optimistic.

Usage: python ftmo_sim.py [csv] [--mode high_winrate] [--risks 0.5,1,1.5,2] [--haircut 0.05]
"""
import argparse
import numpy as np
import pandas as pd
from strategy import params, PRESETS
from backtest import run

DAILY, MAXL, TGT1, TGT2, MIN_DAYS = 5.0, 10.0, 10.0, 5.0, 4


def phase(r, mae, day, start, risk, target):
    """Run one phase from trade index `start`. Returns (outcome, next_index, trades_used, days_used)."""
    eq, d0, day_start_bal, days = 0.0, None, 0.0, set()
    for k in range(start, len(r)):
        if day[k] != d0:
            d0, day_start_bal = day[k], eq
        days.add(day[k])
        worst = eq - mae[k] * risk                       # floating low while trade is open
        if worst <= -MAXL or worst - day_start_bal <= -DAILY:
            return "fail", k + 1, k - start + 1, len(days)
        eq += r[k] * risk
        if eq <= -MAXL or eq - day_start_bal <= -DAILY:
            return "fail", k + 1, k - start + 1, len(days)
        if eq >= target and len(days) >= MIN_DAYS:
            return "pass", k + 1, k - start + 1, len(days)
    return "unfinished", len(r), len(r) - start, len(days)


def challenge(r, mae, day, start, risk):
    o1, nxt, n1, d1 = phase(r, mae, day, start, risk, TGT1)
    if o1 != "pass":
        return o1, nxt, n1, d1, "phase 1"
    o2, nxt, n2, d2 = phase(r, mae, day, nxt, risk, TGT2)
    return o2, nxt, n1 + n2, d1 + d2, "phase 2"


def historical(t, risk):
    r, mae, day = t.r.values, t.mae_r.values, pd.to_datetime(t.entry_time).dt.date.values
    i, out = 0, []
    while i < len(r):
        o, i, n, d, where = challenge(r, mae, day, i, risk)
        out.append((o, n, d, where))
    return out


def monte_carlo(t, risk, sims=10000, trades_per_day=None, seed=1):
    rng = np.random.default_rng(seed)
    days_span = pd.to_datetime(t.entry_time).dt.date.nunique()
    tpd = trades_per_day or len(t) / days_span           # trades per trading day that had a trade
    res = {"pass": 0, "fail": 0, "unfinished": 0}
    trades_needed = []
    for _ in range(sims):
        idx = rng.integers(0, len(t), 3000)
        r, mae = t.r.values[idx], t.mae_r.values[idx]
        day = np.floor(np.arange(3000) / tpd).astype(int)
        o, _, n, _, _ = challenge(r, mae, day, 0, risk)
        res[o] += 1
        if o == "pass":
            trades_needed.append(n)
    res["pass_pct"] = res["pass"] / sims * 100
    res["median_trades_to_pass"] = int(np.median(trades_needed)) if trades_needed else None
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?", default="EURUSD_H1.csv")
    ap.add_argument("--mode", default="high_winrate", choices=list(PRESETS))
    ap.add_argument("--risks", default="0.5,0.75,1,1.5,2,3")
    ap.add_argument("--haircut", type=float, default=0.0,
                    help="subtract this many R from every trade to stress-test a weaker edge")
    a = ap.parse_args()
    df = pd.read_csv(a.csv, index_col=0, parse_dates=True)
    t, s = run(df, params(a.mode), 1.0)
    t["r"] = t.r - a.haircut
    s["expectancy_R"] = t.r.mean()
    months = (df.index[-1] - df.index[0]).days / 30.4
    tpm = len(t) / months
    print(f"{a.mode}: {len(t)} trades over {months:.1f} months (~{tpm:.0f}/month), "
          f"win rate {s['win_rate']:.1f}%, expectancy {s['expectancy_R']:.3f}R")
    print(f"{'risk%':>6} | {'MC pass%':>8} {'MC fail%':>8} {'median trades':>13} {'~months':>7} | historical runs")
    for rk in [float(x) for x in a.risks.split(",")]:
        mc = monte_carlo(t, rk)
        h = historical(t, rk)
        hs = ", ".join((f"fail in {where} after {n} trades" if o == "fail" else f"{o} ({n} trades)") for o, n, d, where in h)
        mt = mc["median_trades_to_pass"]
        print(f"{rk:6.2f} | {mc['pass_pct']:8.1f} {mc['fail']/100:8.1f} {str(mt):>13} "
              f"{(mt/tpm if mt else float('nan')):7.1f} | {hs}")
