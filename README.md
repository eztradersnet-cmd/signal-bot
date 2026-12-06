# Telegram signal bot (EURUSD, 1h)

Posts BUY/SELL signals with entry, stop loss and take profit to Telegram. It does **not** place trades.

## Strategy
Trend breakout: BUY when a 1h candle closes above the highest high of the previous N candles
*and* price is above the 200 EMA (mirror for SELL). Stop = 2.5 x ATR(14). Take profit = RR x stop.

| Mode | Breakout | Stop | Take profit |
|---|---|---|---|
| `high_winrate` (default) | 50 candles | 2.5 ATR | 0.5 x stop |
| `balanced` | 20 candles | 2.5 ATR | 1.5 x stop |

## ⚠️ Long-term result (Dec 2026 study, EURUSD 1h 2010 to Nov 2026, 1.2 pip cost)
The current bot **loses money over the long run**: 3,030 trades, 65.7% win rate, profit factor 0.87,
about -8% a year at 1% risk, and only a ~4% chance of passing the FTMO 2-Step. It loses even with
zero trading costs. The 2017 sample below was an unusually good year for it.
None of the tested add-ons (EMA 50/200 filter, RSI+Bollinger dip, pullback entry, volatility sizing,
walk-forward selection) produced a usable edge. Details: `research/RESULTS.txt`, code in `research/`.
Data: histdata.com 1-minute bars via the `research-data` workflow (saved on the `data` branch).

## Original backtest (EURUSD 1h, Apr 2017 to Feb 2018, 5,000 candles, 1 pip cost per trade)

| | high_winrate | balanced |
|---|---|---|
| Trades | 144 | 116 |
| Win rate | **75.7%** | 48.3% |
| Avg win / avg loss | +0.47R / -1.03R | +1.47R / -1.03R |
| Profit factor | 1.43 | 1.34 |
| Net return @ 0.5% risk | +7.8% | +10.4% |
| Max drawdown @ 0.5% risk | 1.8% | 4.1% |
| Net return @ 1% risk | +15.5% | +20.8% |
| Max drawdown @ 1% risk | 3.7% | 8.3% |
| Longest losing streak | 3 | 5 |
| Worst day @ 1% risk | -1.0% | -2.1% |

Challenge check (+8% target, 10% max drawdown, 5% daily loss): starting a challenge at every trade,
no start ever breached a limit. At 1% risk, high_winrate passed 76 of 76 starts that finished
(the rest ran out of data). Typical time to +8% at 1% risk was several months, not 30 days.

### Read this before trusting the numbers
* Only 10 months of one pair, and 2017 was a strong EURUSD uptrend, which suits breakouts.
* I tested about 85 setting combinations to find these. The high_winrate preset held up in both
  halves of the data (75.4% / 76.2% win rate), but picking the best of many tests always flatters results.
* A trend pullback strategy I tried first **lost money** on the same data (33% win rate, PF 0.69).
* With 0.5R targets, costs matter a lot: at 2 pips per trade PF falls from 1.43 to 1.31.
* Re-test on recent data before going live: `python fetch_data.py EURUSD=X` then
  `python backtest.py EURUSD_1h.csv` and `python ftmo_sim.py EURUSD_1h.csv`. Same for gold (`GC=F`) or Nasdaq (`NQ=F`).

## FTMO $200k 2-Step check (`python ftmo_sim.py`)
Rules modelled: Phase 1 +10%, Phase 2 +5%, 4 minimum trading days per phase, no time limit,
5% max daily loss (counts open trades, vs. balance at midnight CE(S)T), 10% static max loss.
Holding overnight and over weekends is allowed during both phases. On a **Standard funded**
account you must close before the weekend and avoid 2 min either side of big news; the
**Swing** account has neither rule (leverage 1:30, plenty for 1% risk on EURUSD).

Monte Carlo = the 144 historical trades reshuffled 10,000 times. "Edge halved" subtracts 0.05R
from every trade; "no edge" makes average profit per trade zero.

high_winrate mode (~15 trades a month):

| Risk per trade | $ risk on $200k | Pass both phases | Median time to pass | Pass, edge halved | Pass, no edge |
|---|---|---|---|---|---|
| 0.5% | $1,000 | 100% | ~18 months | 99% | 31% |
| **1%** (recommended) | **$2,000** | **98%** | **~8.5 months** | **88%** | 32% |
| 1.5% | $3,000 | 92% | ~5 months | 75% | 31% |
| 2% | $4,000 | 84% | ~3.5 months | 66% | 32% |
| 3% | $6,000 | 40% | ~1.5 months | n/a | n/a |

On the real trade order, 1% risk passed both phases after 132 trades (about 9 months); 2% passed twice
back to back. The balanced mode passes less often at every risk level (84% at 1%).
These numbers assume the future looks like EURUSD 2017. Treat "edge halved" as the realistic case.

## TradingView version
See `tradingview/TRADINGVIEW_SETUP.md`: same rules as a chart indicator with arrows, SL/TP lines and
alerts that post straight to Telegram via webhook.

## Run it
```
pip install -r requirements.txt
# Telegram: message @BotFather -> /newbot -> copy token. Message your bot once, then open
# https://api.telegram.org/bot<TOKEN>/getUpdates and copy the chat id.
export TELEGRAM_TOKEN=123:abc  TELEGRAM_CHAT_ID=123456789  RISK_PCT=1  ACCOUNT_SIZE=200000     # Windows: set TELEGRAM_TOKEN=...
python bot.py --test     # sends a test message
python bot.py            # runs, checks every 5 min, posts when a candle closes with a signal
                         # one trade at a time (like the backtest); reports when SL or TP is hit
```
Options (environment variables): `SYMBOL` (EURUSD=X, GBPUSD=X, GC=F gold, NQ=F), `MODE`
(high_winrate / balanced), `RISK_PCT`, `ACCOUNT_SIZE` (messages show lot size for USD-quoted pairs). Other symbols are untested: run the backtest on them first.

Files: `strategy.py` (signal rules), `backtest.py` (stats + prop-firm check), `bot.py` (Telegram),
`fetch_data.py` (download fresh data), `ftmo_sim.py` (FTMO pass odds), `EURUSD_H1.csv` (test data).

## Paper-trade scorecard (go/no-go)
Every closed paper trade from both bots is logged to `trades.csv`, and **`TRACKER.md`** shows the
scorecard (open it in the GitHub phone app). Each close message in Telegram ends with a one-line score,
and the `scorecard` workflow sends the full scorecard every Friday 21:40 UTC, or on demand
(Actions > scorecard > Run workflow). Go after 4-6 weeks only if profit factor > 1.2 and worst day loss
< 2% (both bots combined, FTMO day in Prague time, $200k sizing, after estimated costs). Code: `tracker.py`.
