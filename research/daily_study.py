"""Daily multi-market study: (1) dip buying in stock indices above the 200-day average,
(2) daily breakout across 7 markets. FTMO-style costs (spread + overnight financing),
parameters picked on 2010-2017 only, then tested untouched on 2018-2026, and an FTMO
2-Step simulation that starts a new challenge at the start of every month."""
import itertools
import numpy as np, pandas as pd

# Approximate FTMO CFD costs: round-trip spread+commission (% of price) and financing per night (% of price)
COSTS = {"US500": (0.015, 0.020), "US100": (0.015, 0.020), "GER40": (0.02, 0.020),
         "EURUSD": (0.010, 0.006), "USDJPY": (0.012, 0.006), "XAUUSD": (0.03, 0.015), "BTCUSD": (0.10, 0.060)}
INDICES = ["US500", "US100", "GER40"]
ALL = list(COSTS)


def load(m):
    d = pd.read_csv(f"research/daily_{m}.csv", index_col=0, parse_dates=True)
    d = d[(d.High >= d.Low) & (d.Close > 0)]
    c = d.Close
    d["sma200"] = c.rolling(200).mean(); d["ema200"] = c.ewm(span=200, adjust=False).mean()
    d["sma5"] = c.rolling(5).mean()
    tr = pd.concat([d.High - d.Low, (d.High - c.shift()).abs(), (d.Low - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    for n in (2, 10):
        dd = c.diff(); up = dd.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
        dn = (-dd.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean(); d[f"rsi{n}"] = 100 - 100 / (1 + up / dn)
    m15, s15 = c.rolling(15).mean(), c.rolling(15).std(); d["bb_lo"] = m15 - 2 * s15
    for n in (20, 50):
        d[f"hh{n}"] = d.High.rolling(n).max().shift(1); d[f"ll{n}"] = d.Low.rolling(n).min().shift(1)
    return d


def trades_for(m, d, strat, p):
    """One position at a time per market. Signal at close, enter next open. Stop/TP checked intraday
    (gap through stop fills at the open). Rule exits at the close."""
    spread, fin = COSTS[m]
    O, H, L, C, idx = d.Open.values, d.High.values, d.Low.values, d.Close.values, d.index
    out, i, n = [], 201, len(d)
    while i < n - 2:
        r = d.iloc[i]; side = 0
        if strat == "dip":
            dip = (r.rsi2 < p["rsi2"]) if p["entry"] == "rsi2" else (r.rsi10 < 35 and r.Close < r.bb_lo)
            if dip and r.Close > r.sma200:
                side = 1
        else:
            n_ = p["look"]
            if r.Close > r[f"hh{n_}"] and r.Close > r.ema200: side = 1
            elif r.Close < r[f"ll{n_}"] and r.Close < r.ema200: side = -1
        if not side:
            i += 1; continue
        e = O[i + 1]; rd = r.atr * p["stop"]; sl = e - side * rd
        tp = e + side * rd * p["tp"] if p.get("tp") else None
        path = []   # per day: (unrealised R at close, worst R intraday)
        for j in range(i + 1, n):
            lo, hi = (L[j], H[j]) if side == 1 else (H[j], L[j])
            worst = side * (lo - e) / rd
            if side * (lo - sl) <= 0:                         # stop hit (gap-aware)
                fill = O[j] if side * (O[j] - sl) < 0 and j > i + 1 else sl
                xr = side * (fill - e) / rd; reason = "stop"
            elif tp is not None and side * (hi - tp) >= 0:
                xr = side * (tp - e) / rd; reason = "tp"
            elif strat == "dip" and ((p["exit"] == "sma5" and C[j] > d.sma5.iat[j]) or
                                     (p["exit"] == "rsi" and d.rsi10.iat[j] > 55) or j - i >= p["max_days"]):
                xr = side * (C[j] - e) / rd; reason = "rule"
            else:
                path.append((side * (C[j] - e) / rd, worst)); continue
            nights = j - i - 1
            cost = (spread / 100 * e + nights * fin / 100 * e) / rd
            path.append((xr - cost, min(worst, xr - cost)))
            out.append(dict(m=m, entry=idx[i + 1], exit=idx[j], r=xr - cost, gross=xr, days=j - i,
                            path=path, dates=list(idx[i + 1:j + 1])))
            break
        else:
            break
        i = j + 1
    return out


def run(markets, strat, p):
    t = []
    for m in markets:
        t += trades_for(m, DATA[m], strat, p)
    return pd.DataFrame(t)


def summary(t, risk, lo="2010", hi="2027"):
    t = t[(t.entry >= lo) & (t.entry < hi)]
    if len(t) < 5:
        return dict(trades=len(t))
    yrs = max((t.exit.max() - t.entry.min()).days / 365.25, 0.5)
    w, l = t.r[t.r > 0], t.r[t.r <= 0]
    return dict(trades=len(t), per_month=round(len(t) / yrs / 12, 1), win=round((t.r > 0).mean() * 100, 1),
                pf=round(w.sum() / -l.sum(), 2) if len(l) else 99, avg_R=round(t.r.mean(), 3),
                ret_yr=round(t.r.sum() * risk / yrs, 1))


def daily_equity(t, risk):
    """Daily balance (closed P&L) and worst intraday equity for the whole portfolio, in % of start."""
    days = pd.bdate_range("2010-01-01", "2026-12-31")
    real = pd.Series(0.0, days); unreal_worst = pd.Series(0.0, days); unreal_close = pd.Series(0.0, days)
    for _, tr in t.iterrows():
        for k, (dt, (uc, uw)) in enumerate(zip(tr.dates, tr.path)):
            if dt not in real.index: continue
            if k == len(tr.path) - 1:
                real[dt] += tr.r * risk; unreal_worst[dt] += min(uw * risk - tr.r * risk, 0)
            else:
                unreal_close[dt] += uc * risk; unreal_worst[dt] += uw * risk
    bal = real.cumsum()
    return bal, bal + unreal_worst, bal.shift(1).fillna(0)


def ftmo_rolling(t, risk):
    bal, worst, start_bal = daily_equity(t, risk)
    res = []
    starts = [d for d in pd.date_range("2011-01-01", "2026-06-01", freq="MS")]
    for s0 in starts:
        b0 = bal[bal.index >= s0]
        if b0.empty: continue
        i0 = bal.index.get_loc(b0.index[0]); outcome, phase, base, t_days = "unfinished", 1, bal.iloc[i0 - 1] if i0 else 0, 0
        for k in range(i0, len(bal)):
            dd_day = worst.iloc[k] - start_bal.iloc[k]
            if worst.iloc[k] - base <= -10 or dd_day <= -5:
                outcome = f"fail p{phase}"; break
            tgt = 10 if phase == 1 else 5
            if bal.iloc[k] - base >= tgt:
                if phase == 1:
                    phase, base = 2, bal.iloc[k]
                else:
                    outcome = "pass"; t_days = (bal.index[k] - s0).days; break
        res.append((s0, outcome, t_days))
    r = pd.DataFrame(res, columns=["start", "outcome", "days"])
    fin = r[r.outcome != "unfinished"]
    return dict(starts=len(r), passed=int((r.outcome == "pass").sum()), failed=int(fin.outcome.str.startswith("fail").sum()),
                pass_pct=round((fin.outcome == "pass").mean() * 100, 1) if len(fin) else None,
                median_months=round(r[r.outcome == "pass"].days.median() / 30.4, 1) if (r.outcome == "pass").any() else None), r


DATA = {m: load(m) for m in ALL}

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    grids = {
        "dip": (INDICES, 1.0, [dict(entry=e, rsi2=10, exit=x, stop=s, max_days=10)
                               for e in ("rsi2", "rsi10_bb") for x in ("sma5", "rsi") for s in (2.5, 3.5)]),
        "breakout": (ALL, 0.5, [dict(look=lk, stop=2.5, tp=tp) for lk in (20, 50) for tp in (0.5, 1.0, 2.0)]),
    }
    for strat, (mk, risk, grid) in grids.items():
        print(f"\n===== {strat.upper()} on {', '.join(mk)}  (risk {risk}% per trade) =====")
        rows = []
        for p in grid:
            t = run(mk, strat, p)
            rows.append(dict(params=str(p), **{f"train_{k}": v for k, v in summary(t, risk, "2010", "2018").items()
                                                if k in ("trades", "win", "pf", "avg_R")},
                             **{f"test_{k}": v for k, v in summary(t, risk, "2018", "2027").items()
                                if k in ("trades", "win", "pf", "avg_R", "ret_yr")}))
        res = pd.DataFrame(rows); print(res.to_string(index=False))
        best = res.sort_values("train_avg_R", ascending=False).iloc[0]
        print(f"\nPicked on 2010-2017 only: {best.params}")
        p = eval(best.params); t = run(mk, strat, p)
        print("Out-of-sample 2018-2026:", summary(t, risk, "2018", "2027"))
        print("Per market avg R 2018-2026:", t[t.entry >= "2018"].groupby("m").r.mean().round(3).to_dict())
        print("Gross (no cost) avg R 2018-2026:", round(t[t.entry >= "2018"].gross.mean(), 3))
        for rk in (risk / 2, risk, risk * 1.5):
            s, _ = ftmo_rolling(t, rk)
            print(f"FTMO 2-Step, a new challenge every month 2011-2026, risk {rk}%:", s)
