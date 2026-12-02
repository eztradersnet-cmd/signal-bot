"""histdata.com 1-minute bars 2010+ -> 15-minute bars (UTC) for intraday research.
Run by the research-intraday workflow. Pairs: spxusd (US500), nsxusd (US100), grxeur (GER40), xauusd (gold)."""
import glob, os, sys, zipfile, datetime as dt
import pandas as pd
from histdata import download_hist_data as dl
from histdata.api import Platform as P, TimeFrame as TF

pair, name = sys.argv[1], sys.argv[2]
os.makedirs(f"raw_{pair}", exist_ok=True); os.chdir(f"raw_{pair}")
now = dt.date.today()
for y in range(2010, now.year):
    try: dl(year=str(y), month=None, pair=pair, platform=P.GENERIC_ASCII, time_frame=TF.ONE_MINUTE)
    except Exception as e: print(pair, y, "failed:", e)
for m in range(1, now.month + 1):
    try: dl(year=str(now.year), month=str(m), pair=pair, platform=P.GENERIC_ASCII, time_frame=TF.ONE_MINUTE)
    except Exception as e: print(pair, now.year, m, "failed:", e)
fr = []
for z in sorted(glob.glob("*.zip")):
    with zipfile.ZipFile(z) as zf:
        for n in zf.namelist():
            if n.endswith(".csv"):
                fr.append(pd.read_csv(zf.open(n), sep=";", header=None, names=["t", "Open", "High", "Low", "Close", "V"]))
os.chdir("..")
d = pd.concat(fr)
d["t"] = pd.to_datetime(d.t, format="%Y%m%d %H%M%S") + pd.Timedelta(hours=5)   # EST (no DST) -> UTC
d = d.set_index("t").sort_index()
q = d.resample("15min").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
q.to_csv(f"research/m15_{name}.csv.gz")
print(name, len(q), q.index[0], q.index[-1])
