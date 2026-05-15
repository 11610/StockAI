import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

url = (
    "http://push2delay.eastmoney.com/api/qt/clist/get"
    "?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3"
    "&fs=m:90+t:2+f:!50"
    "&fields=f14,f6"
)

with sync_playwright() as p:
    request = p.request.new_context()
    response = request.get(url, timeout=30000)
    data = response.json()
    diff = data.get("data", {}).get("diff", [])
    for item in diff:
        name = item.get("f14")
        if name in ["电子", "通信网络设备及器件", "激光设备", "证券Ⅲ", "磁性材料", "数字芯片设计", "集成电路封测"]:
            f6 = item.get("f6")
            print(f"{name}: f6={f6}, 亿={float(f6)/1e8 if f6 else None}")
