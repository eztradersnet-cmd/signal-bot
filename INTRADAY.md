# Intraday paper bot (about 2 signals a day, max 4)

**PAPER ONLY.** Tested 2010-2026 with costs: no edge (about break-even before the FTMO rules,
26% FTMO pass rate at 0.5% risk, 0% at 0.25%). Use it to watch and learn, not to trade a challenge.

## Rules
* Markets: US500 (or SPY), US100 (or QQQ), GER40, gold. SPY/QQQ are the same trade as US500/US100,
  so each signal shows both. Never take both.
* Opening range: first 60 minutes of each session (New York 9:30, Frankfurt 9:00, London 8:00).
* Only trade breakouts in the direction of the 200-day trend (knowledge-base rule 1).
* Entry: first 15-minute candle that closes beyond the range, within 2 hours. One trade per market per day.
* Stop: other side of the range. Exit: at the session close.
* Max 4 trades a day; no new trades after 2 losses that day. Risk 0.25% per trade ($500 on $200k).

## How it runs
* GitHub workflow `intraday` checks every 15 minutes, Monday to Friday, and posts to the same Telegram bot.
* TradingView alternative: `tradingview/ez_intraday_orb.pine` on a 15-minute chart, one chart per market
  (set the session and time zone in the settings; presets are listed at the top of the script).
  Create an alert with "Any alert() function call" and the same Telegram webhook URL as the other script.
  TradingView can't count trades across charts, so apply the 4-a-day / 2-loss rule yourself there.

Research: `research/intraday_study.py`, `research/intraday_regime.py`, results in `research/RESULTS_intraday*.txt`.
