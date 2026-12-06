"""Telegram signal bot.

Checks the market once per closed candle and posts BUY/SELL signals (entry, stop, take profit)
to a Telegram chat. Signals only: it never places trades.

Setup:
  1. In Telegram, message @BotFather -> /newbot -> copy the token.
  2. Send any message to your new bot, then open
     https://api.telegram.org/bot<TOKEN>/getUpdates and copy "chat":{"id": ...}
  3. Set them as environment variables (or edit config below):
       TELEGRAM_TOKEN=...   TELEGRAM_CHAT_ID=...
  4. python bot.py --test      (sends a test message)
     python bot.py             (runs forever)
"""
import argparse, json, os, time
from datetime import datetime, timezone
import pandas as pd
import requests
import yfinance as yf
from strategy import params, PRESETS, indicators, signal_at

SYMBOL = os.getenv("SYMBOL", "EURUSD=X")     # Yahoo symbol: EURUSD=X, GBPUSD=X, GC=F (gold), NQ=F
INTERVAL = os.getenv("INTERVAL", "1h")        # the backtest used 1h candles
MODE = os.getenv("MODE", "high_winrate")      # or "balanced"
RISK_PCT = float(os.getenv("RISK_PCT", "1.0"))  # % of account to risk per trade (FTMO sim: 1% recommended)
ACCOUNT_SIZE = float(os.getenv("ACCOUNT_SIZE", "200000"))
TOKEN = os.getenv("TELEGRAM_TOKEN", "")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
CHAT_FILE = "chat_id.txt"   # remembers the chat id found automatically, so it keeps working
if not CHAT_ID and os.path.exists(CHAT_FILE):
    CHAT_ID = open(CHAT_FILE).read().strip()
STATE_FILE = "last_signal.json"


def find_chat_id():
    """If no chat id is set, use the most recent chat that messaged the bot (send it "hi" first)."""
    r = requests.get(f"https://api.telegram.org/bot{TOKEN}/getUpdates", timeout=20).json()
    if not r.get("ok"):
        raise SystemExit(f"Telegram rejected the token: {r.get('description')}")
    me = requests.get(f"https://api.telegram.org/bot{TOKEN}/getMe", timeout=20).json().get("result", {})
    print(f"Token OK for @{me.get('username')}; {len(r.get('result', []))} new message(s) waiting")
    for u in reversed(r.get("result", [])):
        msg = u.get("message") or u.get("channel_post") or u.get("my_chat_member") or {}
        if "chat" in msg:
            cid = str(msg["chat"]["id"])
            open(CHAT_FILE, "w").write(cid)
            print(f"Found chat id {cid} and saved it to {CHAT_FILE}.")
            return cid
    raise SystemExit("No chat id: send your bot a message in Telegram first, then run again.")


def send(text):
    global CHAT_ID
    if not TOKEN:
        raise SystemExit("Set TELEGRAM_TOKEN first (see top of bot.py).")
    if not CHAT_ID:
        CHAT_ID = find_chat_id()
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                      data={"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML"}, timeout=20)
    r.raise_for_status()


def fetch():
    df = yf.download(SYMBOL, period="60d", interval=INTERVAL, progress=False, auto_adjust=False)
    if hasattr(df.columns, "levels"):          # newer yfinance returns MultiIndex columns
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close"]].dropna()
    return df.iloc[:-1]                         # drop the candle that is still forming


def lots_line(risk):
    """Lot size for USD-quoted forex pairs (EURUSD, GBPUSD, AUDUSD...): 1 lot = $10 per pip."""
    sym = SYMBOL.replace("=X", "")
    risk_usd = ACCOUNT_SIZE * RISK_PCT / 100
    if len(sym) == 6 and sym.endswith("USD"):
        pips = risk / 0.0001
        return f"Size: {risk_usd / (pips * 10):.2f} lots = ${risk_usd:,.0f} risk ({pips:.1f} pip stop)\n"
    return f"Size: risk ${risk_usd:,.0f} ({RISK_PCT}% of ${ACCOUNT_SIZE:,.0f}); size it so the stop loses that\n"


def fmt(s, digits=5):
    risk = abs(s["entry"] - s["sl"])
    arrow = "🟢 BUY" if s["side"] == "BUY" else "🔴 SELL"
    return (f"<b>{arrow} {SYMBOL.replace('=X', '')}</b>  ({INTERVAL}, {MODE})\n"
            f"Entry: {s['entry']:.{digits}f}\n"
            f"Stop loss: {s['sl']:.{digits}f}\n"
            f"Take profit: {s['tp']:.{digits}f}\n"
            + lots_line(risk) +
            f"Signal candle (open time): {s['time']:%Y-%m-%d %H:%M}\n"
            + ("⚠️ Friday: on an FTMO Standard <b>funded</b> account, close before the weekend.\n"
               if datetime.now(timezone.utc).weekday() == 4 else "") +
            f"📝 <b>PAPER ONLY</b>: unproven, lost money in the 2010-2026 test. Do not trade on a real or challenge account.\n"
            f"<i>Not financial advice.</i>")


def load_state():
    try:
        return json.load(open(STATE_FILE))
    except Exception:
        return {}


def save_state(st):
    json.dump(st, open(STATE_FILE, "w"))


def log_trade(name, t, hit_sl, ts):
    """Add the closed paper trade to trades.csv / TRACKER.md. Never let the tracker stop the bot."""
    try:
        import tracker
        return "\n" + tracker.record(f"{name} {INTERVAL}", name, t["side"], t["time"], t["entry"], t["sl"],
                                      t["sl"] if hit_sl else t["tp"], "stop loss" if hit_sl else "take profit",
                                      ACCOUNT_SIZE * RISK_PCT / 100, closed=ts)
    except Exception as e:
        print("tracker error:", e)
        return ""


def check_once(p):
    """Same as the backtest: one trade at a time. While a signal is open, watch for its SL/TP
    instead of sending new signals; once it closes, report the result and look for the next one."""
    df = indicators(fetch(), p)
    st = load_state()
    digits = 2 if df.Close.iloc[-1] > 100 else 5
    name = SYMBOL.replace("=X", "")
    t = st.get("open")
    last_exit = st.get("last_exit")
    if t:
        after = df[df.index > pd.Timestamp(t["time"])]
        for ts, b in after.iterrows():
            buy = t["side"] == "BUY"
            hit_sl = b.Low <= t["sl"] if buy else b.High >= t["sl"]
            hit_tp = b.High >= t["tp"] if buy else b.Low <= t["tp"]
            if hit_sl or hit_tp:   # if both in one candle, count the stop (like the backtest)
                res = "❌ hit stop loss" if hit_sl else "✅ hit take profit"
                score = log_trade(name, t, hit_sl, ts)
                send(f"📝 Paper: {name} {t['side']} from {t['entry']:.{digits}f} {res}" + score)
                st = {"time": st.get("time"), "last_exit": str(ts)}
                save_state(st)
                print(datetime.now(timezone.utc), "CLOSED", res)
                t, last_exit = None, str(ts)
                break
        if t:
            print(datetime.now(timezone.utc), "trade still open, no new signals")
            return
    s = signal_at(df, len(df) - 1, p)
    fresh = s and str(s["time"]) != st.get("time") and \
        (not last_exit or pd.Timestamp(s["time"]) > pd.Timestamp(last_exit))
    if fresh:
        send(fmt(s, digits))
        save_state({"time": str(s["time"]), "last_exit": last_exit,
                    "open": {k: (str(v) if k == "time" else v) for k, v in s.items()}})
        print(datetime.now(timezone.utc), "SENT", s["side"], s["entry"])
    else:
        print(datetime.now(timezone.utc), "no new signal")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="send a test message and exit")
    ap.add_argument("--once", action="store_true", help="check one time and exit (for cron/Task Scheduler)")
    a = ap.parse_args()
    if MODE not in PRESETS:
        raise SystemExit(f"MODE must be one of {list(PRESETS)}")
    p = params(MODE)
    if a.test:
        send(f"✅ Signal bot connected: {SYMBOL} {INTERVAL} ({MODE})"); print("Test sent."); raise SystemExit
    while True:
        try:
            check_once(p)
        except Exception as e:
            print("error:", e)
            if a.once:
                raise
        if a.once:
            break
        time.sleep(300)   # check every 5 minutes; a signal can only appear when a candle closes
