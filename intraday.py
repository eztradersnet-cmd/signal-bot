"""Intraday opening-range breakout bot (PAPER ONLY: no edge after costs in the 2010-2026 test).

Rules (best-testing version from research/intraday_regime.py):
  * Markets and sessions: US500 & US100 (New York 09:30-16:00), GER40 (Frankfurt 09:00-17:30),
    gold (London 08:00-16:30). SPY/QQQ alternatives are shown on US500/US100 signals: same trade.
  * Opening range = the first 60 minutes of the session.
  * Trend filter (knowledge-base rule 1): only buy if yesterday's close was above the 200-day average,
    only sell if below.
  * Entry: first closed 15-minute candle that closes beyond the range in the trend direction,
    within 2 hours after the range ends. One trade per market per day.
  * Stop loss: the other side of the opening range. No target: exit at the session close.
  * Portfolio: at most 4 trades a day, no new trades after 2 losses that day. Risk 0.25% per trade.
Run every 15 minutes (GitHub workflow "intraday"). State is kept in intraday_state.json.
"""
import json, os
from datetime import datetime, timezone
import pandas as pd
import yfinance as yf
import bot   # reuse Telegram sending + chat id handling

RISK_PCT = float(os.getenv("INTRADAY_RISK_PCT", "0.25"))
ACCOUNT = float(os.getenv("ACCOUNT_SIZE", "200000"))
STATE = "intraday_state.json"
MARKETS = {  # name: (yahoo symbol, tz, open, close, alt etf)
    "US500": ("^GSPC", "America/New_York", "09:30", "16:00", "SPY"),
    "US100": ("^NDX", "America/New_York", "09:30", "16:00", "QQQ"),
    "GER40": ("^GDAXI", "Europe/Berlin", "09:00", "17:30", None),
    "XAUUSD": ("GC=F", "Europe/London", "08:00", "16:30", None),
}
RANGE_BARS, ENTRY_BARS = 4, 8
PAPER = "📝 <b>PAPER ONLY</b>: no edge after costs in the 2010-2026 test. Do not trade it on a real or challenge account."


def flat(df):
    if hasattr(df.columns, "levels"):
        df.columns = df.columns.get_level_values(0)
    return df


def bars(sym, tz):
    d = flat(yf.download(sym, period="5d", interval="15m", progress=False, auto_adjust=False))
    d = d[["Open", "High", "Low", "Close"]].dropna()
    d.index = (d.index.tz_localize("UTC") if d.index.tz is None else d.index).tz_convert(tz)
    now = pd.Timestamp.now(tz=tz)
    return d[d.index + pd.Timedelta(minutes=15) <= now]          # closed candles only


def trend(sym):
    d = flat(yf.download(sym, period="2y", interval="1d", progress=False, auto_adjust=False)).Close.dropna()
    today = pd.Timestamp.now(tz="UTC").date()
    d = d[[ix.date() < today for ix in d.index]]                    # up to yesterday only
    return 1 if d.iloc[-1] > d.rolling(200).mean().iloc[-1] else -1


def load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def run_once():
    st = load()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if st.get("day") != day:
        st = {"day": day, "taken": [], "skip": [], "losses": 0, "open": {}}
    msgs = []
    for name, (sym, tz, o, c, alt) in MARKETS.items():
        d = bars(sym, tz)
        local_today = pd.Timestamp.now(tz=tz).date()
        g = d[(d.index.date == local_today) & (d.index.strftime("%H:%M") >= o) & (d.index.strftime("%H:%M") < c)]
        tr = st["open"].get(name)
        if tr:   # manage open trade: stop on a closed candle, else exit at session close
            after = g[g.index > pd.Timestamp(tr["time"])]
            res = None
            for ts, b in after.iterrows():
                if (tr["side"] == 1 and b.Low <= tr["sl"]) or (tr["side"] == -1 and b.High >= tr["sl"]):
                    res = (tr["sl"], "❌ stop loss"); break
            sess_end = pd.Timestamp(f"{local_today} {c}", tz=tz)
            if not res and pd.Timestamp.now(tz=tz) >= sess_end and len(after):
                res = (after.Close.iloc[-1], "🔔 session close")
            if res:
                r = tr["side"] * (res[0] - tr["entry"]) / abs(tr["entry"] - tr["sl"])
                if r < 0: st["losses"] += 1
                try:
                    import tracker
                    score = "\n" + tracker.record("Intraday ORB", name, tr["side"], tr["time"], tr["entry"], tr["sl"],
                                                  float(res[0]), "stop loss" if "stop" in res[1] else "session close",
                                                  ACCOUNT * RISK_PCT / 100)
                except Exception as e:
                    print("tracker error:", e); score = ""
                msgs.append(f"📝 Paper: {name} {'BUY' if tr['side'] == 1 else 'SELL'} closed at {res[0]:.2f} "
                            f"({res[1]}), {r:+.2f}R before costs" + score)
                del st["open"][name]
            continue
        if name in st["taken"] or name in st["skip"] or len(st["taken"]) >= 4 or st["losses"] >= 2 or len(g) <= RANGE_BARS:
            continue
        hi, lo = g.High.iloc[:RANGE_BARS].max(), g.Low.iloc[:RANGE_BARS].min()
        window = g.iloc[RANGE_BARS:RANGE_BARS + ENTRY_BARS]
        brk = window[(window.Close > hi) | (window.Close < lo)]
        if brk.empty:
            continue
        b = brk.iloc[0]                                   # first breakout of the day only
        if pd.Timestamp.now(tz=tz) - b.name > pd.Timedelta(minutes=60):
            st["skip"].append(name); continue            # too old (missed run): skip, don't chase
        side = 1 if b.Close > hi else -1
        if side != trend(sym):
            st["skip"].append(name); continue            # against the 200-day trend: no trade today
        e, sl = float(b.Close), float(lo if side == 1 else hi)
        risk_usd = ACCOUNT * RISK_PCT / 100; dist = abs(e - sl)
        size = (f"{risk_usd / (dist * 100):.2f} lots (1 lot = 100 oz)" if name == "XAUUSD"
                else f"{risk_usd / dist:.2f} units at 1 per point")
        lines = [f"<b>{'🟢 BUY' if side == 1 else '🔴 SELL'} {name}</b> (opening-range breakout, intraday)",
                 f"Entry: {e:.2f}", f"Stop loss: {sl:.2f} ({dist:.2f} points)", f"Exit: at the {c} session close ({tz.split('/')[1].replace('_', ' ')} time)",
                 f"Size: {size} = ${risk_usd:,.0f} risk ({RISK_PCT}%)",
                 f"Signal candle: {b.name:%H:%M} local"]
        if alt:
            try:
                ap = flat(yf.download(alt, period="1d", interval="1m", progress=False, auto_adjust=False)).Close.dropna()
            except Exception:
                ap = []
            if len(ap):
                a = float(ap.iloc[-1]); asl = a - side * a * dist / e
                lines.append(f"Same trade on {alt}: entry ~{a:.2f}, stop ~{asl:.2f}, about {risk_usd / abs(a - asl):.0f} shares")
        lines.append(f"Trades today: {len(st['taken']) + 1}/4")
        lines.append(PAPER)
        msgs.append("\n".join(lines))
        st["taken"].append(name)
        st["open"][name] = {"side": side, "entry": e, "sl": sl, "time": str(b.name)}
    for m in msgs:
        bot.send(m)
    json.dump(st, open(STATE, "w"))
    print(datetime.now(timezone.utc), f"sent {len(msgs)} message(s); state: {st}")


if __name__ == "__main__":
    import sys
    if "--test" in sys.argv:
        bot.send("✅ Intraday paper bot connected (US500/SPY, US100/QQQ, GER40, gold).\n" + PAPER)
    else:
        run_once()
