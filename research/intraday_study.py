"""Intraday study for a ~4 trades/day system on FTMO CFDs (US500, US100, GER40, gold), 15-minute bars.

Ideas (one trade per market per day at most):
  ORB  opening-range breakout: range = first N minutes after the session open; enter on the first
       15m close beyond it (within 2 hours of the open); stop = other side of the range;
       target = k x range height, or exit at the session close.
  IMOM intraday momentum (US indices): if price at 10:00 NY is above the previous 16:00 close,
       buy at 15:30 and sell at 16:00 (sell short if below). Stop 0.25% away.
Costs: 0.02% of price per round trip (spread + slippage), plus 0.01% extra on stop exits.
Settings are picked on 2010-2017 only and then tested untouched on 2018-2026.
Portfolio rules: max 4 trades a day, no new trades after 2 losses that day."""
import itertools, sys
import numpy as np, pandas as pd

SESS = {  # market: (timezone, open, close)
    "US500": ("America/New_York", "09:30", "16:00"), "US100": ("America/New_York", "09:30", "16:00"),
    "GER40": ("Europe/Berlin", "09:00", "17:30"), "XAUUSD": ("Europe/London", "08:00", "16:30")}
COST, STOP_SLIP = 0.0002, 0.0001


def load(m):
    d = pd.read_csv(f"research/m15_{m}.csv.gz", index_col=0, parse_dates=True)
    tz = SESS[m][0]
    d.index = d.index.tz_localize("UTC").tz_convert(tz)
    d["date"] = d.index.date
    d["tod"] = d.index.strftime("%H:%M")
    return d


def orb_trades(m, d, rng_min, k):
    tz, o, c = SESS[m]
    out = []
    oh, om = map(int, o.split(":"))
    for day, g in d.groupby("date"):
        g = g[(g.tod >= o) & (g.tod < c)]
        if len(g) < 10: continue
        nr = rng_min // 15
        rg = g.iloc[:nr]; hi, lo = rg.High.max(), rg.Low.min(); h = hi - lo
        if h <= 0: continue
        rest = g.iloc[nr:]
        entry_win = rest.iloc[: 8]        # up to 2 hours after the range
        sig = None
        for ts, b in entry_win.iterrows():
            if b.Close > hi: sig = (1, ts, b.Close); break
            if b.Close < lo: sig = (-1, ts, b.Close); break
        if not sig: continue
        side, ts, e = sig
        sl = lo if side == 1 else hi
        risk = abs(e - sl)
        if risk <= 0: continue
        tp = e + side * k * h if k else None
        after = rest[rest.index > ts]
        r, xt, mae = None, None, 0.0
        for t2, b in after.iterrows():
            adv = (e - b.Low) if side == 1 else (b.High - e); mae = max(mae, adv / risk)
            if (side == 1 and b.Low <= sl) or (side == -1 and b.High >= sl):
                r = -1 - STOP_SLIP * e / risk; xt = t2; break
            if tp is not None and ((side == 1 and b.High >= tp) or (side == -1 and b.Low <= tp)):
                r = abs(tp - e) / risk; xt = t2; break
        if r is None:
            if after.empty: continue
            xt = after.index[-1]; r = side * (after.Close.iloc[-1] - e) / risk
        r -= COST * e / risk
        out.append(dict(m=m, idea="ORB", side=side, entry=ts.tz_convert("UTC"), exit=xt.tz_convert("UTC"), r=r,
                        mae=min(max(mae, 0), 1.2), day=ts.tz_convert("UTC").date()))
    return out


def imom_trades(m, d, stop_pct=0.0025):
    out = []
    prev_close = None
    for day, g in d.groupby("date"):
        g = g.set_index("tod")
        if prev_close is not None and "09:45" in g.index and "15:30" in g.index and "15:45" in g.index:
            p10 = g.loc["09:45", "Close"]     # bar ending 10:00
            side = 1 if p10 > prev_close else -1
            e = g.loc["15:15", "Close"] if "15:15" in g.index else None   # bar ending 15:30
            if e:
                last = g.loc[["15:30", "15:45"]]
                risk = e * stop_pct; sl = e - side * risk; r = None
                for _, b in last.iterrows():
                    if (side == 1 and b.Low <= sl) or (side == -1 and b.High >= sl):
                        r = -1 - STOP_SLIP * e / risk; break
                if r is None: r = side * (last.Close.iloc[-1] - e) / risk
                r -= COST * e / risk
                ts = pd.Timestamp(f"{day} 15:30", tz=SESS[m][0]).tz_convert("UTC")
                out.append(dict(m=m, idea="IMOM", entry=ts, exit=ts + pd.Timedelta(minutes=30), r=r, mae=0.5,
                                day=ts.date()))
        if "15:45" in g.index: prev_close = g.loc["15:45", "Close"]
    return out


def summ(t):
    if len(t) == 0: return dict(n=0)
    w, l = t.r[t.r > 0], t.r[t.r <= 0]
    return dict(n=len(t), win=round((t.r > 0).mean() * 100, 1), pf=round(w.sum() / -l.sum(), 2), avg_R=round(t.r.mean(), 3))


def portfolio(t, max_trades=4, max_losses=2):
    keep = []
    for day, g in t.sort_values("entry").groupby("day"):
        taken, closed = [], []
        for _, tr in g.iterrows():
            losses = sum(1 for x in closed if x.exit <= tr.entry and x.r < 0)
            if len(taken) >= max_trades or losses >= max_losses: continue
            taken.append(tr); closed.append(tr)
        keep += taken
    return pd.DataFrame(keep)


def ftmo_monthly(t, risk):
    """New 2-Step challenge each month. Day's worst equity = running min of closed P&L through the day
    (trades are short and mostly sequential), with each trade's adverse move counted."""
    t = t.sort_values("entry")
    days = sorted(t.day.unique())
    day_pnl = t.groupby("day").r.sum() * risk
    worst = {}
    for dday, g in t.groupby("day"):
        run, mn = 0.0, 0.0
        for _, tr in g.iterrows():
            mn = min(mn, run - tr.mae * risk); run += tr.r * risk; mn = min(mn, run)
        worst[dday] = mn
    s = pd.DataFrame({"pnl": day_pnl, "worst": pd.Series(worst)}).sort_index()
    s.index = pd.to_datetime(s.index)
    res = []
    for s0 in pd.date_range(s.index[0] + pd.offsets.MonthBegin(1), s.index[-1] - pd.Timedelta(days=60), freq="MS"):
        x = s[s.index >= s0]; bal, phase, base, out, dtp = 0.0, 1, 0.0, "unfinished", None
        tdays = 0
        for dday, row in x.iterrows():
            if bal + row.worst - base <= -10 + (0 if phase == 1 else 0) or row.worst <= -5 or bal + row.worst <= -10:
                out = f"fail{phase}"; break
            bal += row.pnl; tdays += 1
            if bal - base >= (10 if phase == 1 else 5) and tdays >= 4:
                if phase == 1: phase, base, tdays = 2, bal, 0
                else: out, dtp = "pass", (dday - s0).days; break
        res.append((out, dtp))
    r = pd.DataFrame(res, columns=["out", "days"]); fin = r[r.out != "unfinished"]
    return dict(starts=len(r), pass_pct=round((fin.out == "pass").mean() * 100, 1) if len(fin) else None,
                fail_pct=round(fin.out.str.startswith("fail").mean() * 100, 1) if len(fin) else None,
                median_days_to_pass=r[r.out == "pass"].days.median())


if __name__ == "__main__":
    pd.set_option("display.width", 220)
    D = {m: load(m) for m in SESS}
    print("Data:", {m: f"{d.index[0].date()}..{d.index[-1].date()}" for m, d in D.items()})
    train = lambda t: t[t.entry < pd.Timestamp("2018-01-01", tz="UTC")]
    test = lambda t: t[t.entry >= pd.Timestamp("2018-01-01", tz="UTC")]
    chosen, rows = {}, []
    for m, d in D.items():
        best = None
        for rng_min, k in itertools.product((15, 30, 60), (1.0, 2.0, None)):
            t = pd.DataFrame(orb_trades(m, d, rng_min, k))
            a, b = summ(train(t)), summ(test(t))
            rows.append(dict(market=m, idea=f"ORB {rng_min}m, target {k or 'close'}", **{f"train_{x}": v for x, v in a.items()},
                             **{f"test_{x}": v for x, v in b.items()}))
            if best is None or a["avg_R"] > best[0]: best = (a["avg_R"], t, f"ORB {rng_min}m target {k or 'close'}")
        chosen[m] = best
        if m in ("US500", "US100"):
            t = pd.DataFrame(imom_trades(m, d))
            a, b = summ(train(t)), summ(test(t))
            rows.append(dict(market=m, idea="IMOM 10:00->last 30m", **{f"train_{x}": v for x, v in a.items()},
                             **{f"test_{x}": v for x, v in b.items()}))
            if a["avg_R"] > chosen[m][0]: chosen[m] = (a["avg_R"], t, "IMOM")
    print(pd.DataFrame(rows).to_string(index=False))
    print("\nPicked per market using 2010-2017 only:", {m: v[2] for m, v in chosen.items()})
    # only keep markets whose pick was profitable in training
    use = {m: v for m, v in chosen.items() if v[0] > 0}
    print("Markets kept (positive in training):", list(use))
    allt = pd.concat([v[1] for v in use.values()])
    pf = portfolio(allt)
    print("\nPortfolio, max 4/day, stop after 2 losses:")
    print("  2010-2017 (training):", summ(train(pf)), " trades/day:", round(len(train(pf)) / train(pf).day.nunique(), 2))
    print("  2018-2026 (unseen):  ", summ(test(pf)), " trades/day:", round(len(test(pf)) / test(pf).day.nunique(), 2))
    print("  2018-2026 by market:", test(pf).groupby("m").r.mean().round(3).to_dict())
    print("  2018-2026 by year:", test(pf).groupby(test(pf).entry.dt.year).r.mean().round(3).to_dict())
    for risk in (0.25, 0.5, 0.75):
        print(f"  FTMO monthly starts 2018-2026, risk {risk}%:", ftmo_monthly(test(pf), risk))
    pf.to_pickle("/tmp/intraday_pf.pkl")
