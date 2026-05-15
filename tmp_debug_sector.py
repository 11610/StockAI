import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright
import pandas as pd

# Fetch both APIs
url1 = (
    "http://push2delay.eastmoney.com/api/qt/clist/get"
    "?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3"
    "&fs=m:90+t:2+f:!50"
    "&fields=f12,f14,f3,f104,f105,f106"
)
url2 = (
    "http://push2delay.eastmoney.com/api/qt/clist/get"
    "?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f62"
    "&fs=m:90+t:2+f:!50"
    "&fields=f14,f62"
)

with sync_playwright() as p:
    request = p.request.new_context()
    r1 = request.get(url1, timeout=30000).json()
    r2 = request.get(url2, timeout=30000).json()
    
    sectors = {item["f14"]: item for item in r1["data"]["diff"]}
    flows = {item["f14"]: item.get("f62") for item in r2["data"]["diff"]}
    
    for name in ["数字芯片设计", "集成电路封测", "半导体", "半导体设备", "半导体材料", "电子", "证券Ⅲ", "磁性材料"]:
        if name in sectors:
            s = sectors[name]
            up = s.get("f104", 0)
            down = s.get("f105", 0)
            flat = s.get("f106", 0)
            total = up + down + flat
            ratio = up / total if total > 0 else 0
            flow = flows.get(name)
            if flow is not None:
                flow = float(flow) / 1e8
            print(f"{name}: pct={s['f3']}, up_ratio={ratio:.2f}, flow={flow}")
        else:
            print(f"{name}: NOT FOUND")
