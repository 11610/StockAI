import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

# Try sector history via different endpoints
sector_code = "BK1626"  # 稀土

urls = [
    f"http://push2delay.eastmoney.com/api/qt/stock/kline/get?secid=90.{sector_code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=1&beg=20250301&end=20260511",
    f"https://push2.eastmoney.com/api/qt/stock/kline/get?secid=90.{sector_code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=1&beg=20250301&end=20260511",
    f"http://7.push2.eastmoney.com/api/qt/stock/kline/get?secid=90.{sector_code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=1&beg=20250301&end=20260511",
]

with sync_playwright() as p:
    request = p.request.new_context()
    for url in urls:
        print(f"Trying: {url[:80]}...")
        try:
            response = request.get(url, timeout=30000)
            print(f"  Status: {response.status}")
            if response.status == 200:
                data = response.json()
                klines = data.get("data", {}).get("klines", [])
                print(f"  Got {len(klines)} klines")
                if klines:
                    print(f"  First: {klines[0]}")
                    print(f"  Last: {klines[-1]}")
                    break
        except Exception as e:
            print(f"  Error: {e}")
