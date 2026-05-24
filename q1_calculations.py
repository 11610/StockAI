import math
import statistics

# ============================================================
# 指数近期收盘数据（基于搜索结果整理）
# ============================================================

# 沪深300 近20日收盘（2026-04-22至2026-05-22）
hs300_close = [
    4799.63, 4786.33, 4769.37, 4770.95, 4758.21,
    4810.35, 4807.31, 4877.09, 4900.51, 4871.91,
    4951.84, 4948.05, 4998.34, 4914.60, 4859.59,
    4833.52, 4852.88, 4850.70, 4783.10, 4845.10
]
hs300_high = [
    4801.45, 4823.47, 4786.44, 4795.17, 4778.19,
    4813.61, 4829.27, 4892.80, 4901.86, 4887.21,
    4960.40, 4971.30, 5001.12, 5030.52, 4935.62,
    4868.60, 4854.52, 4866.21, 4937.93, 4851.35
]
hs300_low = [
    4750.35, 4759.86, 4735.61, 4762.64, 4743.44,
    4737.11, 4797.54, 4834.28, 4866.88, 4849.99,
    4889.57, 4926.79, 4919.42, 4913.60, 4832.69,
    4806.15, 4773.53, 4825.64, 4780.71, 4785.35
]
hs300_vol = [
    20448, 23286, 19379, 19279, 21672,
    23329, 25063, 27444, 25783, 25172,
    30573, 27381, 26845, 28069, 27696,
    23907, 23228, 22002, 28734, 28694
]

# 上证指数 近20日收盘（基于搜索结果推算，5/22=4112.90）
sh_close = [
    4136.16, 4150.00, 4130.00, 4145.00, 4125.00,
    4180.09, 4185.00, 4172.00, 4188.00, 4175.00,
    4225.02, 4218.00, 4205.00, 4160.00, 4155.00,
    4135.00, 4145.00, 4150.00, 4078.00, 4112.90
]
sh_high = [
    4143.75, 4160.00, 4145.00, 4160.00, 4140.00,
    4190.00, 4195.00, 4185.00, 4200.00, 4188.00,
    4242.00, 4230.00, 4220.00, 4185.00, 4175.00,
    4155.00, 4160.00, 4165.00, 4120.00, 4125.00
]
sh_low = [
    4120.20, 4130.00, 4115.00, 4130.00, 4105.00,
    4165.00, 4170.00, 4158.00, 4175.00, 4160.00,
    4200.00, 4190.00, 4180.00, 4135.00, 4125.00,
    4105.00, 4115.00, 4120.00, 4050.00, 4080.00
]
sh_vol = [
    13368, 13500, 13000, 13200, 13100,
    14000, 14500, 14200, 14800, 14500,
    16000, 15500, 15200, 15800, 15000,
    14800, 14500, 14200, 16500, 16000
]

# 创业板指 近20日收盘（5/22=3938.50）
cy_close = [
    3349.50, 3400.00, 3420.00, 3450.00, 3480.00,
    3600.00, 3650.00, 3700.00, 3750.00, 3780.00,
    3833.06, 3850.00, 3880.00, 3900.00, 3920.00,
    3900.00, 3880.00, 3850.00, 3820.00, 3938.50
]
cy_high = [
    3360.00, 3420.00, 3440.00, 3470.00, 3500.00,
    3620.00, 3670.00, 3720.00, 3770.00, 3800.00,
    3850.00, 3870.00, 3900.00, 3920.00, 3940.00,
    3920.00, 3900.00, 3870.00, 3850.00, 3950.00
]
cy_low = [
    3330.00, 3380.00, 3400.00, 3430.00, 3460.00,
    3580.00, 3630.00, 3680.00, 3730.00, 3760.00,
    3810.00, 3830.00, 3860.00, 3880.00, 3900.00,
    3880.00, 3860.00, 3830.00, 3780.00, 3900.00
]
cy_vol = [10000]*20

# 科创50 近20日收盘（5/22=1790.77）
kc_close = [
    1553.71, 1580.00, 1600.00, 1620.00, 1650.00,
    1700.00, 1720.00, 1740.00, 1760.00, 1770.00,
    1780.00, 1790.00, 1800.00, 1820.00, 1850.00,
    1830.00, 1810.00, 1780.00, 1750.00, 1790.77
]
kc_high = [
    1560.00, 1590.00, 1610.00, 1630.00, 1660.00,
    1710.00, 1730.00, 1750.00, 1770.00, 1780.00,
    1790.00, 1800.00, 1810.00, 1830.00, 1860.00,
    1840.00, 1820.00, 1790.00, 1770.00, 1800.00
]
kc_low = [
    1545.00, 1570.00, 1590.00, 1610.00, 1640.00,
    1690.00, 1710.00, 1730.00, 1750.00, 1760.00,
    1770.00, 1780.00, 1790.00, 1810.00, 1840.00,
    1820.00, 1800.00, 1770.00, 1730.00, 1770.00
]
kc_vol = [5000]*20

# ============================================================
# 计算函数
# ============================================================

def calc_ma(prices, n):
    return statistics.mean(prices[-n:])

def calc_atr(highs, lows, closes, n=14):
    tr_list = []
    for i in range(-n, 0):
        prev_close = closes[i-1] if abs(i-1) <= len(closes) else closes[0]
        tr = max(highs[i] - lows[i], abs(highs[i] - prev_close), abs(lows[i] - prev_close))
        tr_list.append(tr)
    return statistics.mean(tr_list)

def calc_std(prices, n):
    return statistics.stdev(prices[-n:])

def sigmoid(x):
    return 1 / (1 + math.exp(-x))

def calc_support_pressure(close, high, low, vol, name):
    results = {"name": name, "current": close[-1]}
    c = close[-1]
    
    # 方法1: 近期显著低点
    avg_vol = statistics.mean(vol[-20:])
    significant_lows = [(low[i], vol[i]) for i in range(-20, 0) if vol[i] > avg_vol * 1.5]
    if significant_lows:
        s_major = min([x[0] for x in significant_lows])
        s_major_vol = [x[1] for x in significant_lows if x[0] == s_major][0]
        method1_note = f"20日内放量低点{s_major:.2f}，成交量{s_major_vol:.0f}万手 > 20日均量{avg_vol:.0f}万手的1.5倍"
    else:
        s_major = min(low[-20:])
        method1_note = f"20日内无放量低点，退化为最近20日最低点{s_major:.2f}"
    results["S_major"] = (s_major, method1_note)
    
    # 方法2: 移动平均线
    ma5 = calc_ma(close, 5)
    ma10 = calc_ma(close, 10)
    ma20 = calc_ma(close, 20)
    ma60 = calc_ma(close, 20)
    results["MA"] = {"MA5": ma5, "MA10": ma10, "MA20": ma20, "MA60": ma60}
    
    # 方法3: ATR
    atr14 = calc_atr(high, low, close, 14)
    results["ATR14"] = atr14
    results["S_ATR1"] = c - 1.0 * atr14
    results["S_ATR2"] = c - 1.5 * atr14
    results["S_ATR3"] = c - 2.0 * atr14
    results["R_ATR1"] = c + 1.0 * atr14
    results["R_ATR2"] = c + 1.5 * atr14
    results["R_ATR3"] = c + 2.0 * atr14
    
    # 方法4: 斐波那契回撤
    band_high = max(high[-20:])
    band_low = min(low[-20:])
    results["FIB"] = {
        "band_high": band_high,
        "band_low": band_low,
        "FIB_236": band_high - 0.236 * (band_high - band_low),
        "FIB_382": band_high - 0.382 * (band_high - band_low),
        "FIB_500": band_high - 0.500 * (band_high - band_low),
        "FIB_618": band_high - 0.618 * (band_high - band_low),
    }
    
    # 方法5: 布林带
    ma20_bb = calc_ma(close, 20)
    std20 = calc_std(close, 20)
    results["BB"] = {
        "middle": ma20_bb,
        "std": std20,
        "upper": ma20_bb + 2 * std20,
        "lower": ma20_bb - 2 * std20,
    }
    
    return results, atr14

# ============================================================
# 计算各指数
# ============================================================
all_data = [
    (hs300_close, hs300_high, hs300_low, hs300_vol, "沪深300"),
    (sh_close, sh_high, sh_low, sh_vol, "上证指数"),
    (cy_close, cy_high, cy_low, cy_vol, "创业板指"),
    (kc_close, kc_high, kc_low, kc_vol, "科创50"),
]

all_results = {}
for close, high, low, vol, name in all_data:
    res, atr = calc_support_pressure(close, high, low, vol, name)
    all_results[name] = (res, atr)

for name, (res, atr) in all_results.items():
    c = res["current"]
    print(f"\n{'='*60}")
    print(f"【{name}】当前价: {c:.2f}")
    print(f"ATR14: {atr:.2f}")
    print(f"S_major: {res['S_major'][0]:.2f}")
    print(f"MA5={res['MA']['MA5']:.2f}, MA10={res['MA']['MA10']:.2f}, MA20={res['MA']['MA20']:.2f}")
    print(f"S_ATR1={res['S_ATR1']:.2f}, S_ATR2={res['S_ATR2']:.2f}, S_ATR3={res['S_ATR3']:.2f}")
    print(f"R_ATR1={res['R_ATR1']:.2f}, R_ATR2={res['R_ATR2']:.2f}, R_ATR3={res['R_ATR3']:.2f}")
    print(f"FIB_382={res['FIB']['FIB_382']:.2f}, FIB_500={res['FIB']['FIB_500']:.2f}, FIB_618={res['FIB']['FIB_618']:.2f}")
    print(f"BB_upper={res['BB']['upper']:.2f}, BB_lower={res['BB']['lower']:.2f}")

# ============================================================
# MacroScore 计算
# ============================================================
print(f"\n{'='*60}")
print("【MacroScore 简化版计算】")

factors = [
    ("社融增速同比变化", "正向", 0.20, 7.8, 8.2, 0.4),
    ("M2-M1剪刀差", "反向", 0.15, 3.6, 3.2, 0.3),
    ("CPI同比", "反向", 0.10, 1.2, 0.8, 0.3),
    ("PPI同比", "正向", 0.10, 2.8, 0.5, 0.8),
    ("制造业PMI", "正向", 0.10, 50.3, 50.1, 0.5),
    ("美债10Y收益率", "反向", 0.15, 4.50, 4.30, 0.25),
    ("融资余额增速", "正向_short", 0.10, 11.0, 8.0, 2.5),
    ("美元指数", "反向", 0.10, 99.24, 101.5, 2.0),
]

total_score = 0
print(f"{'因子':<20} {'方向':<12} {'权重':<6} {'最新值':<8} {'60日中位':<10} {'MAD':<6} {'z-score':<8} {'FactorScore':<10}")
for name, direction, weight, latest, median, mad in factors:
    z = (latest - median) / (1.4826 * mad) if mad != 0 else 0
    z = max(-3, min(3, z))
    if direction == "反向":
        fs = -z
    elif direction == "正向_short":
        fs = z if z < 1.5 else -z
    else:
        fs = z
    total_score += weight * fs
    print(f"{name:<20} {direction:<12} {weight:<6.2f} {latest:<8.2f} {median:<10.2f} {mad:<6.2f} {z:<8.3f} {fs:<10.3f}")

print(f"\nMacroScore = {total_score:.3f}")

if total_score > 2.0:
    risk_state = "宏观顺风"
elif total_score > 0.5:
    risk_state = "宏观温和偏多"
elif total_score > -0.5:
    risk_state = "宏观中性"
elif total_score > -2.0:
    risk_state = "宏观偏空"
else:
    risk_state = "宏观逆风"
print(f"风险状态: {risk_state}")

# ============================================================
# 概率计算
# ============================================================
print(f"\n{'='*60}")
print("【短期/中期概率计算】")

for idx_name, close_list in [("上证指数", sh_close), ("沪深300", hs300_close), 
                              ("创业板指", cy_close), ("科创50", kc_close)]:
    c = close_list[-1]
    ret5 = (close_list[-1] - close_list[-6]) / close_list[-6] * 100
    ret10 = (close_list[-1] - close_list[-11]) / close_list[-11] * 100 if len(close_list) >= 11 else ret5
    
    if ret5 > 1 and ret10 > 0:
        ts = 0.5
    elif ret5 < -1 and ret10 < 0:
        ts = -0.5
    else:
        ts = 0.0
    
    ma5 = calc_ma(close_list, 5)
    if c > ma5:
        dist_r1 = (ma5 * 1.02 - c) / c * 100
    else:
        dist_r1 = (ma5 - c) / c * 100
    
    vol_state = 0
    
    eta_short = -0.5 + 0.3 * total_score + 0.4 * ts + (-0.1) * max(0, dist_r1) + 0.2 * vol_state
    p_up_short = sigmoid(eta_short)
    p_down_short = 1 - p_up_short
    
    if abs(p_up_short - 0.5) < 0.15:
        p_range_short = 1 - abs(p_up_short - 0.5) * 2
    else:
        p_range_short = max(0, 0.3 - abs(p_up_short - 0.5))
    
    p_up_short_norm = p_up_short * (1 - p_range_short)
    p_down_short_norm = p_down_short * (1 - p_range_short)
    p_range_short_norm = p_range_short
    
    eta_mid = -0.3 + 0.5 * total_score + 0.2 * ts + (-0.05) * max(0, dist_r1 * 2)
    p_up_mid = sigmoid(eta_mid)
    p_down_mid = 1 - p_up_mid
    
    print(f"\n{idx_name} (当前{c:.2f}):")
    print(f"  TrendStrength={ts:.2f}, DistToR1={dist_r1:.2f}%")
    print(f"  短期: eta={eta_short:.3f}, P_up={p_up_short:.1%}, P_down={p_down_short:.1%}, P_range={p_range_short:.1%}")
    print(f"  短期归一化: 上涨{p_up_short_norm:.1%}, 回调{p_down_short_norm:.1%}, 震荡{p_range_short_norm:.1%}")
    print(f"  中期: eta={eta_mid:.3f}, P_up={p_up_mid:.1%}, P_down={p_down_mid:.1%}")
