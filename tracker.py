"""Paper-trade tracker for the go/no-go decision.

Every closed paper trade from bot.py (EURUSD 1h) and intraday.py (US500/US100/GER40/gold) is appended
to trades.csv. After each close, TRACKER.md is rewritten (opens nicely in the GitHub phone app) and the
Telegram close message gets a one-line scorecard. `python tracker.py --summary` sends the full scorecard.

P&L is in dollars on the $200k FTMO account at each bot's risk (1% EURUSD, 0.25% intraday), after an
estimated cost per trade (spread + commission, see COST). R = profit in units of the initial stop.

Go/no-go (decided by Wes): after 4-6 weeks of paper trading, GO only if
  profit factor > 1.2  AND  worst day loss < 2% of the account.
Days are FTMO days (midnight to midnight Prague time), with both bots' trades added together.
"""
import argparse, csv, os, subprocess, json
from datetime import datetime, timezone
import pandas as pd

TRADES = "trades.csv"
REPORT = "TRACKER.md"
ACCOUNT = float(os.getenv("ACCOUNT_SIZE", "200000"))
PF_MIN, WORST_DAY_MAX_PCT, MIN_WEEKS = 1.2, 2.0, 4
FTMO_TZ = "Europe/Prague"
# Estimated round-trip cost in price units (FTMO-like spread plus commission).
COST = {"EURUSD": 0.00007, "US500": 0.5, "US100": 1.5, "GER40": 1.5, "XAUUSD": 0.35}
FIELDS = ["closed_utc", "bot", "market", "side", "opened_utc", "entry", "stop", "exit", "result",
          "r_gross", "cost_r", "r_net", "risk_usd", "pnl_usd"]


def record(bot, market, side, opened, entry, stop, exit_price, result, risk_usd, closed=None):
    """Append one closed trade and refresh TRACKER.md. Returns a one-line scorecard for Telegram."""
    side = "BUY" if side in ("BUY", 1) else "SELL"
    dist = abs(entry - stop)
    r_gross = (1 if side == "BUY" else -1) * (exit_price - entry) / dist
    cost_r = COST.get(market, 0) / dist
    r_net = r_gross - cost_r
    row = dict(closed_utc=pd.Timestamp(closed or datetime.now(timezone.utc)).tz_convert("UTC").strftime("%Y-%m-%d %H:%M"),
               bot=bot, market=market, side=side,
               opened_utc=pd.Timestamp(opened).tz_convert("UTC").strftime("%Y-%m-%d %H:%M"),
               entry=round(entry, 5), stop=round(stop, 5), exit=round(exit_price, 5), result=result,
               r_gross=round(r_gross, 3), cost_r=round(cost_r, 3), r_net=round(r_net, 3),
               risk_usd=round(risk_usd, 2), pnl_usd=round(r_net * risk_usd, 2))
    new = not os.path.exists(TRADES)
    with open(TRADES, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    s = stats()
    write_report(s)
    return f"{row['r_net']:+.2f}R = ${row['pnl_usd']:+,.0f} after costs\n" + scoreline(s)


def load():
    if not os.path.exists(TRADES):
        return pd.DataFrame(columns=FIELDS)
    d = pd.read_csv(TRADES)
    d["closed"] = pd.to_datetime(d.closed_utc).dt.tz_localize("UTC")
    return d.sort_values("closed")


def stats():
    d = load()
    s = {"n": len(d)}
    if d.empty:
        return s
    p = d.pnl_usd
    wins, losses = p[p > 0].sum(), -p[p < 0].sum()
    d["day"] = d.closed.dt.tz_convert(FTMO_TZ).dt.date
    daily = d.groupby("day").pnl_usd.sum()
    eq = p.cumsum()
    s.update(
        wins=int((p > 0).sum()), win_rate=100 * (p > 0).mean(),
        pf=(wins / losses) if losses else float("inf"),
        pnl=p.sum(), pnl_pct=100 * p.sum() / ACCOUNT,
        worst_day=daily.min(), worst_day_pct=100 * min(daily.min(), 0) / ACCOUNT,
        worst_day_date=str(daily.idxmin()), best_day=daily.max(),
        max_dd_pct=100 * (eq.cummax().clip(lower=0) - eq).max() / ACCOUNT,
        avg_r=d.r_net.mean(), daily=daily, d=d,
        start=d.closed.min(), weeks=(datetime.now(timezone.utc) - d.closed.min()).days / 7,
        by_bot=d.groupby("bot").agg(trades=("pnl_usd", "size"), pnl=("pnl_usd", "sum"),
                                    win_rate=("pnl_usd", lambda x: 100 * (x > 0).mean())),
    )
    s["pf_ok"] = s["pf"] > PF_MIN
    s["day_ok"] = -s["worst_day_pct"] < WORST_DAY_MAX_PCT
    if s["weeks"] < MIN_WEEKS:
        s["verdict"] = (f"⏳ Too early ({s['weeks']:.1f} of {MIN_WEEKS}-6 weeks); "
                        + ("on track" if s["pf_ok"] and s["day_ok"] else "currently failing"))
    else:
        s["verdict"] = "✅ GO" if s["pf_ok"] and s["day_ok"] else "⛔ NO-GO"
    return s


def pf_text(pf):
    return "∞" if pf == float("inf") else f"{pf:.2f}"


def scoreline(s):
    if not s["n"]:
        return "No closed paper trades yet."
    return (f"📊 {s['n']} trades, win {s['win_rate']:.0f}%, PF {pf_text(s['pf'])} {'✅' if s['pf_ok'] else '❌'}, "
            f"worst day {s['worst_day_pct']:.2f}% {'✅' if s['day_ok'] else '❌'}, "
            f"P&L ${s['pnl']:+,.0f} ({s['pnl_pct']:+.2f}%)")


def summary_text(s):
    if not s["n"]:
        return "📊 <b>Paper scorecard</b>\nNo closed paper trades yet."
    lines = ["📊 <b>Paper scorecard</b> (since " + s["start"].strftime("%b %d") + ")",
             f"Verdict: <b>{s['verdict']}</b>",
             f"Profit factor: {pf_text(s['pf'])} (need &gt; {PF_MIN}) {'✅' if s['pf_ok'] else '❌'}",
             f"Worst day: {s['worst_day_pct']:.2f}% on {s['worst_day_date']} (need &lt; {WORST_DAY_MAX_PCT}%) "
             f"{'✅' if s['day_ok'] else '❌'}",
             f"Trades: {s['n']}, win rate {s['win_rate']:.0f}%, avg {s['avg_r']:+.2f}R",
             f"P&amp;L: ${s['pnl']:+,.0f} ({s['pnl_pct']:+.2f}%), max drawdown {s['max_dd_pct']:.2f}%"]
    for b, r in s["by_bot"].iterrows():
        lines.append(f"• {b}: {int(r.trades)} trades, win {r.win_rate:.0f}%, ${r.pnl:+,.0f}")
    lines.append("<i>Paper only, $200k FTMO sizing, after estimated costs.</i>")
    return "\n".join(lines)


def write_report(s=None):
    s = s or stats()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = ["# Paper trading scorecard", "", f"_Updated {now}. Paper only, $200k FTMO sizing "
           "(EURUSD 1% risk, intraday 0.25%), after estimated costs._", ""]
    if not s["n"]:
        out.append("No closed paper trades yet.")
    else:
        ok = lambda b: "✅" if b else "❌"
        out += [f"## Verdict: {s['verdict']}", "",
                "| Go/no-go test | Now | Needed | |", "|---|---|---|---|",
                f"| Profit factor | {pf_text(s['pf'])} | > {PF_MIN} | {ok(s['pf_ok'])} |",
                f"| Worst day | {s['worst_day_pct']:.2f}% ({s['worst_day_date']}) | < {WORST_DAY_MAX_PCT}% loss | {ok(s['day_ok'])} |",
                f"| Weeks of paper trading | {s['weeks']:.1f} | 4 to 6 | {ok(s['weeks'] >= MIN_WEEKS)} |", "",
                "| | |", "|---|---|",
                f"| Closed trades | {s['n']} |", f"| Win rate | {s['win_rate']:.1f}% |",
                f"| Average trade | {s['avg_r']:+.2f}R |",
                f"| Running P&L | ${s['pnl']:+,.0f} ({s['pnl_pct']:+.2f}%) |",
                f"| Max drawdown | {s['max_dd_pct']:.2f}% |",
                f"| Best day | ${s['best_day']:+,.0f} |", "",
                "## By bot", "", "| Bot | Trades | Win rate | P&L |", "|---|---|---|---|"]
        for b, r in s["by_bot"].iterrows():
            out.append(f"| {b} | {int(r.trades)} | {r.win_rate:.0f}% | ${r.pnl:+,.0f} |")
        out += ["", "## Daily P&L (FTMO day, Prague time)", "", "| Day | P&L | % |", "|---|---|---|"]
        for day, v in s["daily"].sort_index(ascending=False).items():
            out.append(f"| {day} | ${v:+,.0f} | {100 * v / ACCOUNT:+.2f}% |")
        out += ["", "## Trades (newest first)", "",
                "| Closed (UTC) | Market | Side | Entry | Exit | Result | R | P&L |", "|---|---|---|---|---|---|---|---|"]
        for _, t in s["d"].iloc[::-1].iterrows():
            out.append(f"| {t.closed_utc} | {t.market} | {t.side} | {t.entry:g} | {t.exit:g} | {t.result} | "
                       f"{t.r_net:+.2f} | ${t.pnl_usd:+,.0f} |")
    out += ["", "Raw data: [trades.csv](trades.csv). Costs per trade (price units): "
            + ", ".join(f"{k} {v}" for k, v in COST.items()) + "."]
    open(REPORT, "w").write("\n".join(out) + "\n")


# ---------- one-time backfill of trades that closed before the tracker existed ----------
def _git_states(path):
    log = subprocess.run(["git", "log", "--reverse", "--format=%H", "--", path], capture_output=True, text=True).stdout.split()
    for c in log:
        try:
            yield json.loads(subprocess.run(["git", "show", f"{c}:{path}"], capture_output=True, text=True).stdout)
        except Exception:
            pass


def backfill():
    """Rebuild closed trades from the git history of the bots' state files, replaying them on Yahoo data."""
    import yfinance as yf
    from intraday import MARKETS, RISK_PCT as IR, flat
    from bot import SYMBOL, RISK_PCT as BR
    if os.path.exists(TRADES):
        os.remove(TRADES)
    seen = {}
    for st in _git_states("last_signal.json"):
        if st.get("open"):
            seen[st["open"]["time"]] = st["open"]
    h = flat(yf.download(SYMBOL, period="60d", interval="1h", progress=False, auto_adjust=False))
    for t in seen.values():
        after = h[h.index > pd.Timestamp(t["time"])]
        for ts, b in after.iterrows():
            buy = t["side"] == "BUY"
            hit_sl = b.Low <= t["sl"] if buy else b.High >= t["sl"]
            hit_tp = b.High >= t["tp"] if buy else b.Low <= t["tp"]
            if hit_sl or hit_tp:
                record("EURUSD 1h", SYMBOL.replace("=X", ""), t["side"], t["time"], t["entry"], t["sl"],
                       t["sl"] if hit_sl else t["tp"], "stop loss" if hit_sl else "take profit",
                       ACCOUNT * BR / 100, closed=ts)
                print("backfilled EURUSD", t["time"], "SL" if hit_sl else "TP")
                break
    opens = {}
    for st in _git_states("intraday_state.json"):
        for name, t in st.get("open", {}).items():
            opens[(name, t["time"])] = t
    for (name, _), t in opens.items():
        sym, tz, o, c, _alt = MARKETS[name]
        d = flat(yf.download(sym, period="30d", interval="15m", progress=False, auto_adjust=False))
        d.index = (d.index.tz_localize("UTC") if d.index.tz is None else d.index).tz_convert(tz)
        t0 = pd.Timestamp(t["time"]).tz_convert(tz)
        g = d[(d.index > t0) & (d.index.date == t0.date()) & (d.index.strftime("%H:%M") < c)]
        res = None
        for ts, b in g.iterrows():
            if (t["side"] == 1 and b.Low <= t["sl"]) or (t["side"] == -1 and b.High >= t["sl"]):
                res = (t["sl"], "stop loss", ts); break
        if not res and len(g):
            res = (float(g.Close.iloc[-1]), "session close", g.index[-1] + pd.Timedelta(minutes=15))
        if res:
            record("Intraday ORB", name, t["side"], t["time"], t["entry"], t["sl"], res[0], res[1],
                   ACCOUNT * IR / 100, closed=res[2])
            print("backfilled", name, t["time"], res[1], res[0])
    d = load()
    if len(d):   # keep chronological order
        d[FIELDS].to_csv(TRADES, index=False)
    write_report()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", action="store_true", help="send the full scorecard to Telegram")
    ap.add_argument("--backfill", action="store_true", help="rebuild trades.csv from git history")
    a = ap.parse_args()
    if a.backfill:
        backfill()
    s = stats()
    write_report(s)
    print(summary_text(s))
    if a.summary:
        import bot
        bot.send(summary_text(s))
