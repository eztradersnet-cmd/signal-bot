"""Backtest the strategy and check it against prop-firm rules.

Usage: python backtest.py [csv] [--mode high_winrate|balanced] [--risk 0.5]
Assumptions: 1 trade at a time, fill at signal-bar close, if SL and TP are both hit
in the same bar we count the LOSS (conservative), cost = SPREAD_PIPS per trade.
"""
import argparse
import pandas as pd
from strategy import params, PRESETS, indicators, signal_at

PIP = 0.0001
SPREAD_PIPS = 1.0


def run(df, p, risk_pct):
    df = indicators(df, p)
    trades, i, n = [], p["ema_slow"], len(df)
    while i < n - 1:
        s = signal_at(df, i, p)
        if not s:
            i += 1
            continue
        risk = abs(s["entry"] - s["sl"])
        cost_r = SPREAD_PIPS * PIP / risk
        mae = 0.0
        for j in range(i + 1, n):
            b = df.iloc[j]
            adverse = (s["entry"] - b.Low) if s["side"] == "BUY" else (b.High - s["entry"])
            mae = max(mae, min(adverse / risk, 1.0))
            hit_sl = b.Low <= s["sl"] if s["side"] == "BUY" else b.High >= s["sl"]
            hit_tp = b.High >= s["tp"] if s["side"] == "BUY" else b.Low <= s["tp"]
            if hit_sl or hit_tp:
                r = -1.0 if hit_sl else p["rr"]
                trades.append(dict(entry_time=s["time"], exit_time=df.index[j], side=s["side"],
                                   r=r - cost_r, mae_r=mae + cost_r))
                break
        else:
            break
        i = j + 1
    t = pd.DataFrame(trades)
    if t.empty:
        return t, {}
    # equity with fixed % risk of STARTING balance (how prop accounts are usually measured)
    t["pnl_pct"] = t.r * risk_pct
    t["equity"] = 100 + t.pnl_pct.cumsum()
    peak = t.equity.cummax().clip(lower=100)
    t["dd"] = peak - t.equity
    daily = t.groupby(pd.to_datetime(t.exit_time).dt.date).pnl_pct.sum()
    wins = t[t.r > 0]
    losses = t[t.r <= 0]
    stats = dict(
        trades=len(t),
        win_rate=len(wins) / len(t) * 100,
        avg_win_R=wins.r.mean() if len(wins) else 0,
        avg_loss_R=losses.r.mean() if len(losses) else 0,
        profit_factor=wins.r.sum() / -losses.r.sum() if len(losses) else float("inf"),
        expectancy_R=t.r.mean(),
        net_return_pct=t.pnl_pct.sum(),
        max_dd_pct=t.dd.max(),
        worst_day_pct=daily.min(),
        max_losing_streak=int((t.r <= 0).astype(int).groupby((t.r > 0).cumsum()).sum().max()),
    )
    return t, stats


def challenge_sim(t, target=8.0, max_dd=10.0, daily_dd=5.0):
    """Start a fresh challenge at every trade; does it hit +target before breaching a limit?"""
    res = {"pass": 0, "fail": 0, "unfinished": 0}
    days = pd.to_datetime(t.exit_time).dt.date.values
    for k in range(len(t)):
        eq, day, day_pnl, outcome = 0.0, None, 0.0, "unfinished"
        for m in range(k, len(t)):
            if days[m] != day:
                day, day_pnl = days[m], 0.0
            eq += t.pnl_pct.iat[m]
            day_pnl += t.pnl_pct.iat[m]
            if eq <= -max_dd or day_pnl <= -daily_dd:
                outcome = "fail"; break
            if eq >= target:
                outcome = "pass"; break
        res[outcome] += 1
    done = res["pass"] + res["fail"]
    res["note"] = "each trade is a new start; 'unfinished' = ran out of data first"
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?", default="EURUSD_H1.csv")
    ap.add_argument("--mode", default="high_winrate", choices=list(PRESETS))
    ap.add_argument("--risk", type=float, default=0.5, help="% of account risked per trade")
    a = ap.parse_args()
    df = pd.read_csv(a.csv, index_col=0, parse_dates=True)
    p = params(a.mode)
    t, s = run(df, p, a.risk)
    print(f"Mode: {a.mode}  risk/trade: {a.risk}%")
    print(f"Data: {df.index[0]} -> {df.index[-1]} ({len(df)} bars)")
    for k, v in s.items():
        print(f"  {k:18s} {v:.2f}" if isinstance(v, float) else f"  {k:18s} {v}")
    print("  challenge sim (+8% target, 10% max DD, 5% daily):", challenge_sim(t))
