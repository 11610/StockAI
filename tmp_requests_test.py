import sys
sys.stdout.reconfigure(encoding="utf-8")
import requests

sector_code = "BK1626"
url = f"http://push2delay.eastmoney.com/api/qt/stock/kline/get?secid=90.{sector_code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=1&beg=20250401&end=20260511"

try:
    r = requests.get(url, timeout=30)
    print(f"Status: {r.status_code}")
    data = r.json()
    print(f"Data keys: {data.keys()}")
    inner = data.get("data")
    if inner:
        print(f"Inner keys: {inner.keys()}")
        klines = inner.get("klines", [])
        print(f"Klines: {len(klines)}")
        if klines:
            print(f"First: {klines[0]}")
    else:
        print("No data key")
        print(f"Response: {r.text[:500]}")
except Exception as e:
    print(f"Error: {e}")
