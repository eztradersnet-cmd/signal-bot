"""Download up to ~2 years of 1h candles from Yahoo so you can backtest on recent data.
Usage: python fetch_data.py EURUSD=X   ->  writes EURUSD_1h.csv
Then:  python backtest.py EURUSD_1h.csv --mode high_winrate
"""
import sys
import yfinance as yf

sym = sys.argv[1] if len(sys.argv) > 1 else "EURUSD=X"
df = yf.download(sym, period="729d", interval="1h", progress=False, auto_adjust=False)
if hasattr(df.columns, "levels"):
    df.columns = df.columns.get_level_values(0)
out = sym.replace("=X", "").replace("=F", "") + "_1h.csv"
df[["Open", "High", "Low", "Close"]].dropna().to_csv(out)
print(f"Saved {len(df)} candles to {out}")
