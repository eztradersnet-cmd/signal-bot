"""Signal logic shared by the backtest and the live bot.

Trend breakout strategy (simple and transparent):
  * Trend filter: only BUY when the close is above EMA(200), only SELL when below it
  * Trigger: the bar closes above the highest high (BUY) or below the lowest low (SELL)
    of the previous LOOKBACK bars -> enter at that close
  * Stop loss: STOP_ATR x ATR(14) from entry
  * Take profit: RR x the stop distance

Two presets (pick with MODE):
  high_winrate : 50-bar breakout, 2.5 ATR stop, TP = 0.5R  (wins often, wins small)
  balanced     : 20-bar breakout, 2.5 ATR stop, TP = 1.5R  (wins less often, wins bigger)
"""
import pandas as pd

PRESETS = {
    "high_winrate": dict(lookback=50, stop_atr=2.5, rr=0.5),
    "balanced":     dict(lookback=20, stop_atr=2.5, rr=1.5),
}
BASE = dict(ema_slow=200, atr_len=14)


def params(mode="high_winrate", **overrides):
    return {**BASE, **PRESETS[mode], **overrides}


def indicators(df, p):
    df = df.copy()
    df["ema_s"] = df.Close.ewm(span=p["ema_slow"], adjust=False).mean()
    tr = pd.concat([df.High - df.Low, (df.High - df.Close.shift()).abs(),
                    (df.Low - df.Close.shift()).abs()], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1 / p["atr_len"], adjust=False).mean()
    df["hh"] = df.High.rolling(p["lookback"]).max().shift(1)   # previous N bars only
    df["ll"] = df.Low.rolling(p["lookback"]).min().shift(1)
    return df


def signal_at(df, i, p):
    """Signal for bar i using only data up to and including bar i (no look-ahead), or None."""
    if i < max(p["ema_slow"], p["lookback"]) + 1:
        return None
    r = df.iloc[i]
    sd = r.atr * p["stop_atr"]
    if r.Close > r.hh and r.Close > r.ema_s:
        return dict(side="BUY", entry=r.Close, sl=r.Close - sd, tp=r.Close + sd * p["rr"], time=df.index[i])
    if r.Close < r.ll and r.Close < r.ema_s:
        return dict(side="SELL", entry=r.Close, sl=r.Close + sd, tp=r.Close - sd * p["rr"], time=df.index[i])
    return None
