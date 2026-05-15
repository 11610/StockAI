# 五维评分计算脚本
sectors = [
    {"name": "电子/半导体/芯片", "涨跌幅": -1.5, "放量倍数": 1.8, "资金净流入": -202, "启动天数": 8, "催化剂": "AI算力需求、台积电2030年半导体市场1.5万亿美元预测、存储芯片涨价", "催化剂质量": "policy_industry"},
    {"name": "电力/电网设备", "涨跌幅": -1.2, "放量倍数": 1.5, "资金净流入": -15, "启动天数": 7, "催化剂": "迎峰度夏、算电协同政策、电力体制改革", "催化剂质量": "policy_industry"},
    {"name": "工业气体", "涨跌幅": 3.5, "放量倍数": 2.2, "资金净流入": 8, "启动天数": 2, "催化剂": "光刻机/半导体产业链带动、特种气体需求、中船特气20cm涨停", "催化剂质量": "policy_industry"},
    {"name": "环氧丙烷/化工", "涨跌幅": 3.0, "放量倍数": 2.0, "资金净流入": 5, "启动天数": 2, "催化剂": "硫磺价格年内涨超80%、化工品涨价", "催化剂质量": "cycle"},
    {"name": "光伏设备", "涨跌幅": 2.5, "放量倍数": 2.5, "资金净流入": 25, "启动天数": 3, "催化剂": "光伏反内卷、太空光伏概念、中美会谈缓解出口限制预期", "催化剂质量": "policy_industry"},
    {"name": "银行", "涨跌幅": 0.8, "放量倍数": 1.3, "资金净流入": 6, "启动天数": 2, "催化剂": "防御属性、高股息、中美会谈避险情绪", "催化剂质量": "defensive"},
    {"name": "航运港口", "涨跌幅": 2.0, "放量倍数": 1.8, "资金净流入": 3, "启动天数": 2, "催化剂": "中美会谈、贸易预期改善、招商南油涨停", "催化剂质量": "event"},
    {"name": "猪肉/养殖", "涨跌幅": 2.0, "放量倍数": 1.6, "资金净流入": 2, "启动天数": 2, "催化剂": "猪价超跌反弹预期、天域生物4月销售数据向好", "催化剂质量": "cycle"},
    {"name": "稀土/小金属", "涨跌幅": -3.0, "放量倍数": 1.5, "资金净流入": -30, "启动天数": 10, "催化剂": "前期地缘溢价、资源重估，现获利回吐", "催化剂质量": "cycle"},
    {"name": "能源金属/锂矿", "涨跌幅": -2.5, "放量倍数": 1.3, "资金净流入": -25, "启动天数": 5, "催化剂": "锂价低迷、前期涨幅获利回吐", "催化剂质量": "cycle"},
]

macro_bearish = True

def score_dim1(涨跌幅):
    if macro_bearish:
        if 涨跌幅 > 5:
            return None, "单向排除A: 涨幅>5%"
        if 4 <= 涨跌幅 <= 5:
            return None, "单向排除A(宏观偏空): 4%-5%直接排除"
        if 2 <= 涨跌幅 <= 4:
            return 80 + (涨跌幅 - 2) * 10, None
        if 0.5 <= 涨跌幅 < 2:
            return 30, None
        if 涨跌幅 < 0.5:
            return 0, None
    else:
        if 涨跌幅 > 5:
            return None, "单向排除A: 涨幅>5%"
        if 4 <= 涨跌幅 <= 5:
            return 50, None
        if 1.5 <= 涨跌幅 < 4:
            return 80 + (涨跌幅 - 1.5) * 8, None
        if 0.5 <= 涨跌幅 < 1.5:
            return 40, None
        if 涨跌幅 < 0.5:
            return 0, None

def score_dim2(放量倍数):
    if 放量倍数 > 3.0:
        return 70
    elif 1.5 <= 放量倍数 <= 3.0:
        return 100
    elif 1.2 <= 放量倍数 < 1.5:
        return 50
    else:
        return 10

def score_dim3(资金净流入):
    if 资金净流入 > 0:
        return min(100, 80 + 资金净流入 * 0.5)
    elif 资金净流入 == 0:
        return 50
    else:
        return max(0, 20 + 资金净流入 * 0.1)

def score_dim4(启动天数):
    if 启动天数 >= 6:
        return 0, "接盘警告: 启动>=6天"
    elif 启动天数 >= 4:
        return 30, None
    elif 启动天数 == 3:
        return 70, None
    else:
        return 100, None

def score_dim5(催化剂质量):
    if 催化剂质量 == "policy_industry":
        return 90
    elif 催化剂质量 == "event":
        return 80
    elif 催化剂质量 == "cycle":
        return 50
    elif 催化剂质量 == "defensive":
        return 60
    else:
        return 20

print("=" * 100)
print("A股板块五维评分分析（2026年5月14日午盘数据）")
print("=" * 100)
print("【宏观背景】偏空模式：沪指跌1.02%，深成指跌1.6%，创业板指跌1.93%，4305只个股下跌")
print("【规则说明】宏观偏空时：涨幅门槛提高至2%，4%-5%区间直接排除")
print("=" * 100)

results = []
for s in sectors:
    name = s["name"]
    dim1, exclude1 = score_dim1(s["涨跌幅"])
    dim2 = score_dim2(s["放量倍数"])
    dim3 = score_dim3(s["资金净流入"])
    dim4, exclude4 = score_dim4(s["启动天数"])
    dim5 = score_dim5(s["催化剂质量"])
    
    if exclude1:
        status = f"排除 ({exclude1})"
        total = 0
    elif exclude4 and dim4 == 0:
        status = f"排除 ({exclude4})"
        total = 0
    else:
        total = dim1 * 0.20 + dim2 * 0.25 + dim3 * 0.25 + dim4 * 0.20 + dim5 * 0.10
        if dim3 <= 0 and total < 70:
            status = f"排除 (单向排除B: 资金流出且综合分{total:.1f}<70)"
        elif total >= 60:
            status = f"候选 (综合分{total:.1f})"
        else:
            status = f"排除 (综合分{total:.1f}<60)"
    
    results.append({"name": name, "dim1": dim1, "dim2": dim2, "dim3": dim3, "dim4": dim4, "dim5": dim5, "total": total, "status": status, "data": s})
    
    print(f"\n【{name}】")
    print(f"  数据: 涨跌幅={s['涨跌幅']:+.1f}%, 放量{s['放量倍数']:.1f}倍, 资金{'+' if s['资金净流入']>0 else ''}{s['资金净流入']:.0f}亿, 启动第{s['启动天数']}天")
    print(f"  催化剂: {s['催化剂']}")
    if exclude1:
        print(f"  维度1(涨幅): {exclude1}")
    else:
        print(f"  维度1(涨幅,20%): {dim1:.0f}分 | 维度2(量能,25%): {dim2:.0f}分 | 维度3(资金,25%): {dim3:.0f}分")
        print(f"  维度4(启动,20%): {dim4:.0f}分 | 维度5(催化,10%): {dim5:.0f}分")
    if not exclude1:
        print(f"  综合分: {total:.1f} -> {status}")

print("\n" + "=" * 100)
print("【候选板块排序】")
print("=" * 100)
candidates = [r for r in results if "候选" in r["status"]]
candidates.sort(key=lambda x: x["total"], reverse=True)
for i, c in enumerate(candidates, 1):
    print(f"{i}. {c['name']} - 综合分{c['total']:.1f}")
    print(f"   五维: 涨幅{c['dim1']:.0f} | 量能{c['dim2']:.0f} | 资金{c['dim3']:.0f} | 启动{c['dim4']:.0f} | 催化{c['dim5']:.0f}")

print("\n【排除板块汇总】")
excluded = [r for r in results if "排除" in r["status"]]
for e in excluded:
    print(f"  - {e['name']}: {e['status']}")
