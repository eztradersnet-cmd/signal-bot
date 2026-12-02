"""Strategy variants for the upgrade study. Each returns a signal function sig(df, i) -> dict|None
working on a frame prepared by prep(). All use the same SL/TP mechanics as the live bot."""
import numpy as np
import pandas as pd


def prep(df):
    df = df.copy()
    c = df.Close
    df["ema50"] = c.ewm(span=50, adjust=False).mean()
    df["ema200"] = c.ewm(span=200, adjust=False).mean()
    tr = pd.concat([df.High - df.Low, (df.High - c.shift()).abs(), (df.Low - c.shift()).abs()], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    df["rsi"] = 100 - 100 / (1 + up / dn)
    m, s = c.rolling(20).mean(), c.rolling(20).std()
    df["bb_lo"], df["bb_hi"] = m - 2 * s, m + 2 * s
    for n in (20, 50):
        df[f"hh{n}"] = df.High.rolling(n).max().shift(1)
        df[f"ll{n}"] = df.Low.rolling(n).min().shift(1)
    # realised volatility regime: ATR relative to its 1-year median
    df["atr_rel"] = df.atr / df.atr.rolling(24 * 250, min_periods=500).median()
    return df


def make(entry="breakout50", regime=None, stop_atr=2.5, rr=0.5):
    def sig(df, i):
        r = df.iloc[i]
        if np.isnan(r.ema200) or np.isnan(r.atr):
            return None
        up_ok = r.Close > r.ema200
        dn_ok = r.Close < r.ema200
        if regime == "ema50_200":
            up_ok &= r.ema50 > r.ema200
            dn_ok &= r.ema50 < r.ema200
        long_ = short = False
        if entry.startswith("breakout"):
            n = int(entry[8:])
            long_, short = r.Close > r[f"hh{n}"], r.Close < r[f"ll{n}"]
        elif entry == "rsi_bb_dip":          # dip in an uptrend: oversold + below lower band
            long_ = r.rsi < 30 and r.Close < r.bb_lo
            short = r.rsi > 70 and r.Close > r.bb_hi
        elif entry == "pullback":            # RSI pulls back to 40 then turns up, in trend
            p = df.rsi.iat[i - 1]
            long_ = p < 40 <= r.rsi
            short = p > 60 >= r.rsi
        sd = r.atr * stop_atr
        if long_ and up_ok:
            return dict(side="BUY", entry=r.Close, sl=r.Close - sd, tp=r.Close + sd * rr, i=i)
        if short and dn_ok:
            return dict(side="SELL", entry=r.Close, sl=r.Close + sd, tp=r.Close - sd * rr, i=i)
        return None
    return sig


def simulate(df, sig, spread_pips=1.0, start=0, end=None):
    """One trade at a time, enter at signal close, conservative same-bar SL-first. Returns trades."""
    end = end or len(df)
    H, L, idx = df.High.values, df.Low.values, df.index
    out, i = [], max(start, 250)
    while i < end - 1:
        s = sig(df, i)
        if not s:
            i += 1
            continue
        risk = abs(s["entry"] - s["sl"]); cost = spread_pips * 1e-4 / risk
        mae = 0.0
        for j in range(i + 1, len(df)):
            buy = s["side"] == "BUY"
            adv = (s["entry"] - L[j]) if buy else (H[j] - s["entry"])
            mae = max(mae, min(adv / risk, 1.0))
            hit_sl = L[j] <= s["sl"] if buy else H[j] >= s["sl"]
            hit_tp = H[j] >= s["tp"] if buy else L[j] <= s["tp"]
            if hit_sl or hit_tp:
                out.append(dict(entry_time=idx[i], exit_time=idx[j],
                                r=(-1.0 if hit_sl else s["tp_r"] if "tp_r" in s else abs(s["tp"] - s["entry"]) / risk) - cost,
                                mae_r=mae + cost, atr_rel=df.atr_rel.iat[i]))
                break
        else:
            break
        i = j + 1
    return pd.DataFrame(out)
