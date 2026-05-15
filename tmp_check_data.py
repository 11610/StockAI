import sys
sys.stdout.reconfigure(encoding="utf-8")
import json
from playwright.sync_api import sync_playwright
import pandas as pd

# Fetch sector list
url1 = (
    "http://push2delay.eastmoney.com/api/qt/clist/get"
    "?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3"
    "&fs=m:90+t:2+f:!50"
    "&fields=f12,f14,f3,f4,f5,f6,f7,f8,f9,f10,f104,f105,f106,f128,f136,f140,f141"
)

with sync_playwright() as p:
    request = p.request.new_context()
    response = request.get(url1, timeout=30000)
    data = response.json()
    diff = data.get("data", {}).get("diff", [])
    df = pd.DataFrame(diff)
    rename_map = {
        "f12": "code", "f14": "name", "f3": "pct", "f6": "amount",
        "f8": "turnover", "f104": "up", "f105": "down", "f106": "flat",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
    for col in ["pct", "amount", "turnover", "up", "down", "flat"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["total"] = df["up"] + df["down"] + df["flat"]
    df["up_ratio"] = df["up"] / df["total"]
    df = df[df["pct"] >= 1.0]
    df = df[df["pct"] <= 5.0]
    df = df[df["up_ratio"] >= 0.4]
    df = df.sort_values("pct", ascending=False).head(15)
    
    print(df[["name", "pct", "amount", "turnover", "up", "down", "flat", "up_ratio"]].to_string(index=False))
