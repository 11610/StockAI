import sys
sys.stdout.reconfigure(encoding="utf-8")
import requests

sector_code = "BK1626"
# Try without fqt parameter and with different klt
urls = [
    f"http://push2delay.eastmoney.com/api/qt/stock/kline/get?secid=90.{sector_code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&beg=20250101&end=20260511",
    f"http://push2delay.eastmoney.com/api/qt/stock/kline/get?secid=90.{sector_code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=0&beg=20250101&end=20260511",
    f"http://push2delay.eastmoney.com/api/qt/stock/kline/get?secid=90.{sector_code}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=2&beg=20250101&end=20260511",
]

for url in urls:
    try:
        r = requests.get(url, timeout=30)
        data = r.json()
        inner = data.get("data", {})
        print(f"URL: {url[60:70]}... dktotal={inner.get('dktotal')}, klines={len(inner.get('klines', []))}")
    except Exception as e:
        print(f"Error: {e}")
