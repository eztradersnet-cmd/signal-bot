"""Daily OHLC 2009+ from Yahoo for the multi-market study (run by research-daily workflow)."""
import yfinance as yf
SYMS = {"US500": "^GSPC", "US100": "^NDX", "GER40": "^GDAXI", "EURUSD": "EURUSD=X",
        "USDJPY": "JPY=X", "XAUUSD": "GC=F", "BTCUSD": "BTC-USD"}
for name, s in SYMS.items():
    d = yf.download(s, start="2009-01-01", interval="1d", progress=False, auto_adjust=False)
    if hasattr(d.columns, "levels"):
        d.columns = d.columns.get_level_values(0)
    d = d[["Open", "High", "Low", "Close"]].dropna()
    d.to_csv(f"research/daily_{name}.csv")
    print(name, len(d), d.index[0].date(), d.index[-1].date())
