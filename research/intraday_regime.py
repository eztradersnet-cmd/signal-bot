"""Re-test opening-range breakouts with Wes's knowledge-base rule 1 (regime first):
only breakouts in the direction of the 200-day trend, optionally only when daily ADX(14) > 20.
Same costs and 2010-2017 (pick) / 2018-2026 (unseen) split as intraday_study.py."""
import sys; sys.path.insert(0, "research")
import numpy as np, pandas as pd
import intraday_study as S

def daily_regime(d):
    day = d.groupby("date").agg(High=("High", "max"), Low=("Low", "min"), Close=("Close", "last"))
    c = day.Close; day["sma200"] = c.rolling(200).mean()
    up, dn = day.High.diff(), -day.Low.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0); ndm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = pd.concat([day.High - day.Low, (day.High - c.shift()).abs(), (day.Low - c.shift()).abs()], axis=1).max(axis=1)
    a = lambda x: pd.Series(np.asarray(x, float), index=day.index).ewm(alpha=1 / 14, adjust=False).mean()
    atr = a(tr); pdi, ndi = 100 * a(pdm) / atr, 100 * a(ndm) / atr
    day["adx"] = (100 * (pdi - ndi).abs() / (pdi + ndi)).ewm(alpha=1 / 14, adjust=False).mean()
    day["trend"] = np.sign(c - day.sma200).shift(1); day["adx_y"] = day.adx.shift(1)   # yesterday only
    return day[["trend", "adx_y"]]

T0 = pd.Timestamp("2018-01-01", tz="UTC")
rows, keep = [], {}
for m in S.SESS:
    d = S.load(m); reg = daily_regime(d)
    for rng_min, k in ((30, None), (30, 2.0), (60, None), (60, 2.0)):
        t = pd.DataFrame(S.orb_trades(m, d, rng_min, k))
        t["ldate"] = t.entry.dt.tz_convert(S.SESS[m][0]).dt.date
        t = t.join(reg, on="ldate")
        for filt in ("trend", "trend+adx"):
            f = t[t.side == t.trend]
            if filt == "trend+adx": f = f[f.adx_y > 20]
            a, b = S.summ(f[f.entry < T0]), S.summ(f[f.entry >= T0])
            name = f"{m} ORB {rng_min}m target {k or 'close'} {filt}"
            rows.append(dict(setup=name, **{f"train_{x}": v for x, v in a.items()}, **{f"test_{x}": v for x, v in b.items()}))
            keep[name] = f
res = pd.DataFrame(rows); pd.set_option("display.width", 220); print(res.to_string(index=False))
res.to_pickle("/tmp/regime_res.pkl"); pd.to_pickle(keep, "/tmp/regime_trades.pkl")
