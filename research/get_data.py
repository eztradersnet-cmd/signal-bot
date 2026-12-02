"""Download EURUSD history for research: histdata.com 1-minute bars (2010+) resampled to 1h,
plus Yahoo 1h for the last ~2 years as a cross-check. Run by the research-data workflow."""
import glob, io, os, zipfile, datetime as dt
import pandas as pd
from histdata import download_hist_data as dl
from histdata.api import Platform as P, TimeFrame as TF

os.makedirs("raw", exist_ok=True); os.chdir("raw")
now = dt.date.today()
for y in range(2010, now.year):
    try:
        dl(year=str(y), month=None, pair="eurusd", platform=P.GENERIC_ASCII, time_frame=TF.ONE_MINUTE)
    except Exception as e:
        print("year", y, "failed:", e)
for m in range(1, now.month + 1):
    try:
        dl(year=str(now.year), month=str(m), pair="eurusd", platform=P.GENERIC_ASCII, time_frame=TF.ONE_MINUTE)
    except Exception as e:
        print("month", m, "failed:", e)
frames = []
for z in sorted(glob.glob("*.zip")):
    with zipfile.ZipFile(z) as zf:
        for n in zf.namelist():
            if n.endswith(".csv"):
                d = pd.read_csv(zf.open(n), sep=";", header=None,
                                names=["t", "Open", "High", "Low", "Close", "V"])
                frames.append(d)
os.chdir("..")
d = pd.concat(frames)
# histdata time is EST without daylight saving (UTC-5)
d["t"] = pd.to_datetime(d.t, format="%Y%m%d %H%M%S") + pd.Timedelta(hours=5)
d = d.set_index("t").sort_index()
h = d.resample("1h").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
h.to_csv("research/EURUSD_1h_2010_now.csv")
print("histdata 1h bars:", len(h), h.index[0], h.index[-1])
try:
    import yfinance as yf
    y = yf.download("EURUSD=X", period="729d", interval="1h", progress=False, auto_adjust=False)
    if hasattr(y.columns, "levels"):
        y.columns = y.columns.get_level_values(0)
    y[["Open", "High", "Low", "Close"]].dropna().to_csv("research/EURUSD_1h_yahoo.csv")
    print("yahoo 1h bars:", len(y))
except Exception as e:
    print("yahoo failed:", e)
