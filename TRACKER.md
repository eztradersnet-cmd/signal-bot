# Paper trading scorecard

_Updated 2026-12-07 21:55 UTC. Paper only, $200k FTMO sizing (EURUSD 1% risk, intraday 0.25%), after estimated costs._

## Verdict: ⏳ Too early (0.6 of 4-6 weeks); currently failing

| Go/no-go test | Now | Needed | |
|---|---|---|---|
| Profit factor | 0.62 | > 1.2 | ❌ |
| Worst day | -0.87% (2026-12-03) | < 2.0% loss | ✅ |
| Weeks of paper trading | 0.6 | 4 to 6 | ❌ |

| | |
|---|---|
| Closed trades | 6 |
| Win rate | 66.7% |
| Average trade | -0.04R |
| Running P&L | $-960 (-0.48%) |
| Max drawdown | 1.03% |
| Best day | $+1,186 |

## By bot

| Bot | Trades | Win rate | P&L |
|---|---|---|---|
| EURUSD 1h | 2 | 50% | $-1,120 |
| Intraday ORB | 4 | 75% | $+160 |

## Daily P&L (FTMO day, Prague time)

| Day | P&L | % |
|---|---|---|
| 2026-12-07 | $-408 | -0.20% |
| 2026-12-04 | $+1,186 | +0.59% |
| 2026-12-03 | $-1,738 | -0.87% |

## Trades (newest first)

| Closed (UTC) | Market | Side | Entry | Exit | Result | R | P&L |
|---|---|---|---|---|---|---|---|
| 2026-12-07 21:55 | US500 | SELL | 7227.8 | 7222.57 | session close | +0.12 | $+63 |
| 2026-12-07 17:18 | GER40 | BUY | 25893.7 | 25789.8 | session close | -0.94 | $-471 |
| 2026-12-04 16:30 | GER40 | BUY | 25833.6 | 25907.8 | session close | +0.48 | $+242 |
| 2026-12-04 10:00 | EURUSD | SELL | 1.08085 | 1.0796 | take profit | +0.47 | $+944 |
| 2026-12-03 21:00 | US500 | BUY | 7382.07 | 7406.41 | session close | +0.65 | $+326 |
| 2026-12-03 10:00 | EURUSD | SELL | 1.0819 | 1.08408 | stop loss | -1.03 | $-2,064 |

Raw data: [trades.csv](trades.csv). Costs per trade (price units): EURUSD 7e-05, US500 0.5, US100 1.5, GER40 1.5, XAUUSD 0.35.
