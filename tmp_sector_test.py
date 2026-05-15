import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

url = "http://push2delay.eastmoney.com/api/qt/clist/get?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3&fs=m:90+t:2+f:!50&fields=f12,f14,f3,f104,f105,f106,f107"

with sync_playwright() as p:
    request = p.request.new_context()
    response = request.get(url, timeout=30000)
    data = response.json()
    diff = data.get("data", {}).get("diff", [])
    
    print("Top 10:")
    for i in range(min(10, len(diff))):
        d = diff[i]
        print(f"{d['f14']}: 涨跌幅={d['f3']}, f104={d['f104']}, f105={d['f105']}, f106={d['f106']}, f107={d['f107']}")
    
    print("\nLast 5:")
    for i in range(max(0, len(diff)-5), len(diff)):
        d = diff[i]
        print(f"{d['f14']}: 涨跌幅={d['f3']}, f104={d['f104']}, f105={d['f105']}, f106={d['f106']}, f107={d['f107']}")
