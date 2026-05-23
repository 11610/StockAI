#!/usr/bin/env python3
"""
收盘数据本地读取脚本 — 纯本地文件，不联网

功能:
  1. 从本地CSV读取指数收盘数据（上证/创业板/科创50/沪深300）
  2. 从本地CSV读取板块涨跌幅数据
  3. 从本地CSV读取个股涨跌幅数据（Q3推荐列表）
  4. 保存为结构化JSON供数据分析使用

数据输入:
  data/inputs/indices_{date}.csv   指数数据
  data/inputs/sectors_{date}.csv   板块数据
  data/inputs/stocks_{date}.csv    个股数据

用法:
    # 从本地CSV读取并转换为标准JSON
    python tools/fetch_market_data.py --date 2026-05-22

    # 生成空数据模板（用于手动填写）
    python tools/fetch_market_data.py --date 2026-05-22 --template

    # 从自定义目录读取
    python tools/fetch_market_data.py --date 2026-05-22 --input-dir data/inputs/custom

CSV格式说明:
  指数CSV (indices_YYYY-MM-DD.csv):
    代码,名称,开盘,收盘,最高,最低,涨跌幅,成交量
    000001,上证指数,3370.5,3380.2,3385.0,3365.3,0.32,325000000

  板块CSV (sectors_YYYY-MM-DD.csv):
    板块,涨跌额,涨跌幅
    半导体,12.5,1.85

  个股CSV (stocks_YYYY-MM-DD.csv):
    代码,名称,开盘,收盘,最高,最低,涨跌幅,成交量
    601138,工业富联,25.3,25.8,26.0,25.1,1.98,1250000

注意:
  - 列名支持中英文自动识别
  - 涨跌幅字段支持带%号或不带
  - 数据来自Wind/Choice手动导出或人工录入，已复核
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path("D:/StockAI")
INPUT_DIR = PROJECT_ROOT / "data" / "inputs"
DATA_DIR = PROJECT_ROOT / "data" / "market_data"
PRODUCTS_DIR = PROJECT_ROOT / "data" / "products"

# 默认指数代码映射
INDEX_CODES = {
    "000001": "上证指数",
    "399006": "创业板指",
    "000688": "科创50",
    "000300": "沪深300",
}

# 列名映射（支持中英文）
COLUMN_MAP = {
    # 代码
    "代码": "code", "code": "code", "symbol": "code", "股票代码": "code",
    # 名称
    "名称": "name", "name": "name", "股票名称": "name", "简称": "name",
    # 开盘
    "开盘": "open", "open": "open", "开盘价": "open",
    # 收盘
    "收盘": "close", "close": "close", "收盘价": "close", "最新价": "close",
    # 最高
    "最高": "high", "high": "high", "最高价": "high",
    # 最低
    "最低": "low", "low": "low", "最低价": "low",
    # 涨跌幅
    "涨跌幅": "change_pct", "change_pct": "change_pct", "涨跌幅(%)": "change_pct",
    "涨幅": "change_pct", "涨跌": "change_pct", "pct_change": "change_pct",
    # 涨跌额
    "涨跌额": "change", "change": "change", "涨跌值": "change",
    # 成交量
    "成交量": "volume", "volume": "volume", "vol": "volume", "成交额": "amount",
    # 板块
    "板块": "sector", "sector": "sector", "行业": "sector", "板块名称": "sector",
}


def normalize_header(header: str) -> str:
    """标准化列名"""
    h = header.strip().replace(" ", "").replace("\u3000", "")
    return COLUMN_MAP.get(h, h)


def parse_number(val) -> float:
    """解析数值，处理%号和逗号"""
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", "").replace("，", "")
    # 处理%号
    if "%" in s:
        s = s.replace("%", "")
        return float(s)
    try:
        return float(s)
    except (ValueError, TypeError):
        return 0.0


def parse_int(val) -> int:
    """解析整数"""
    return int(parse_number(val))


def read_csv_dict(path: Path) -> list[dict]:
    """读取CSV为字典列表，自动标准化列名"""
    if not path.exists():
        return []

    rows = []
    with open(path, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        try:
            headers = next(reader)
        except StopIteration:
            return []

        normalized_headers = [normalize_header(h) for h in headers]

        for row in reader:
            if not row or all(not c.strip() for c in row):
                continue
            d = {}
            for h, v in zip(normalized_headers, row):
                d[h] = v.strip()
            rows.append(d)

    return rows


def read_index_data(date_str: str, input_dir: Path) -> dict:
    """从本地CSV读取指数数据"""
    path = input_dir / f"indices_{date_str}.csv"
    rows = read_csv_dict(path)

    if not rows:
        print(f"[WARN] 指数数据文件不存在或为空: {path}")
        return {}

    results = {}
    for row in rows:
        code = row.get("code", "")
        if not code:
            continue

        name = row.get("name", INDEX_CODES.get(code, code))
        results[code] = {
            "name": name,
            "date": date_str,
            "open": parse_number(row.get("open", 0)),
            "close": parse_number(row.get("close", 0)),
            "high": parse_number(row.get("high", 0)),
            "low": parse_number(row.get("low", 0)),
            "change_pct": parse_number(row.get("change_pct", 0)),
            "volume": parse_int(row.get("volume", 0)),
        }

    print(f"[OK] 读取指数数据: {len(results)} 个")
    return results


def read_sector_data(date_str: str, input_dir: Path) -> dict:
    """从本地CSV读取板块数据"""
    path = input_dir / f"sectors_{date_str}.csv"
    rows = read_csv_dict(path)

    if not rows:
        print(f"[WARN] 板块数据文件不存在或为空: {path}")
        return {}

    results = {}
    for row in rows:
        sector = row.get("sector", "")
        if not sector:
            continue

        results[sector] = {
            "change": parse_number(row.get("change", 0)),
            "change_pct": parse_number(row.get("change_pct", 0)),
        }

    print(f"[OK] 读取板块数据: {len(results)} 个")
    return results


def read_stock_data(date_str: str, input_dir: Path, codes: list[str] = None) -> dict:
    """从本地CSV读取个股数据"""
    path = input_dir / f"stocks_{date_str}.csv"
    rows = read_csv_dict(path)

    if not rows:
        print(f"[WARN] 个股数据文件不存在或为空: {path}")
        return {}

    results = {}
    for row in rows:
        code = row.get("code", "")
        if not code:
            continue
        # 如果指定了codes列表，只读取列表中的股票
        if codes and code not in codes:
            continue

        results[code] = {
            "name": row.get("name", ""),
            "open": parse_number(row.get("open", 0)),
            "close": parse_number(row.get("close", 0)),
            "high": parse_number(row.get("high", 0)),
            "low": parse_number(row.get("low", 0)),
            "change_pct": parse_number(row.get("change_pct", 0)),
            "volume": parse_int(row.get("volume", 0)),
        }

    print(f"[OK] 读取个股数据: {len(results)} 只")
    return results


def save_market_data(date_str: str, data: dict):
    """保存为标准JSON"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fpath = DATA_DIR / f"{date_str}.json"
    fpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 市场数据已保存: {fpath}")


def generate_templates(date_str: str, input_dir: Path, q3_codes: list[str] = None):
    """生成空CSV模板，供手动填写"""
    input_dir.mkdir(parents=True, exist_ok=True)

    # 指数模板
    index_path = input_dir / f"indices_{date_str}.csv"
    with open(index_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["代码", "名称", "开盘", "收盘", "最高", "最低", "涨跌幅", "成交量"])
        for code, name in INDEX_CODES.items():
            writer.writerow([code, name, "", "", "", "", "", ""])
    print(f"[OK] 生成指数模板: {index_path}")

    # 板块模板
    sector_path = input_dir / f"sectors_{date_str}.csv"
    with open(sector_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["板块", "涨跌额", "涨跌幅"])
        # 写入一些常见板块作为示例
        sample_sectors = ["半导体", "白酒", "新能源", "医药", "银行", "保险", "券商", "人工智能", "机器人", "军工"]
        for s in sample_sectors:
            writer.writerow([s, "", ""])
    print(f"[OK] 生成板块模板: {sector_path}")

    # 个股模板
    stock_path = input_dir / f"stocks_{date_str}.csv"
    with open(stock_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["代码", "名称", "开盘", "收盘", "最高", "最低", "涨跌幅", "成交量"])

        # 如果有Q3推荐列表，自动填充代码和名称
        if q3_codes:
            q3_path = PRODUCTS_DIR / date_str / "Q3_product.json"
            q3_names = {}
            if q3_path.exists():
                q3_data = json.loads(q3_path.read_text(encoding="utf-8"))
                for s in q3_data.get("recommended_stocks", []):
                    q3_names[s.get("code", "")] = s.get("name", "")

            for code in q3_codes:
                writer.writerow([code, q3_names.get(code, ""), "", "", "", "", "", ""])
        else:
            # 空模板
            writer.writerow(["", "", "", "", "", "", "", ""])

    print(f"[OK] 生成个股模板: {stock_path}")
    print(f"\n[INFO] 模板已生成，请手动填写数据后重新运行本脚本")


def main():
    parser = argparse.ArgumentParser(description="收盘数据本地读取脚本（不联网）")
    parser.add_argument("--date", required=True, help="日期 YYYY-MM-DD")
    parser.add_argument("--input-dir", default=str(INPUT_DIR), help="输入CSV目录")
    parser.add_argument("--template", action="store_true", help="生成空CSV模板（用于手动填写）")
    parser.add_argument("--q3-codes", help="Q3推荐股票代码，逗号分隔")
    args = parser.parse_args()

    input_dir = Path(args.input_dir)

    # 生成模板模式
    if args.template:
        codes = [c.strip() for c in args.q3_codes.split(",")] if args.q3_codes else None
        generate_templates(args.date, input_dir, codes)
        return

    print(f"\n{'='*60}")
    print(f"读取本地市场数据: {args.date}")
    print(f"输入目录: {input_dir}")
    print(f"{'='*60}")

    data = {
        "date": args.date,
        "timestamp": datetime.now().isoformat(),
        "source": "local_csv",
        "note": "数据来自本地CSV文件，已由人工复核",
    }

    # 读取指数数据
    print("\n[1/3] 读取指数数据...")
    data["indices"] = read_index_data(args.date, input_dir)

    # 读取板块数据
    print("[2/3] 读取板块数据...")
    data["sectors"] = read_sector_data(args.date, input_dir)

    # 读取个股数据
    print("[3/3] 读取个股数据...")
    codes = []
    if args.q3_codes:
        codes = [c.strip() for c in args.q3_codes.split(",")]
    elif (PRODUCTS_DIR / args.date / "Q3_product.json").exists():
        q3 = json.loads((PRODUCTS_DIR / args.date / "Q3_product.json").read_text(encoding="utf-8"))
        codes = [s["code"] for s in q3.get("recommended_stocks", [])]

    data["stocks"] = read_stock_data(args.date, input_dir, codes)

    # 保存
    save_market_data(args.date, data)

    print("\n[OK] 本地数据读取完成！")
    print(f"  指数: {len(data['indices'])} 个")
    print(f"  板块: {len(data['sectors'])} 个")
    print(f"  个股: {len(data['stocks'])} 只")

    # 如果数据缺失较多，提示生成模板
    missing = []
    if not data["indices"]:
        missing.append("指数")
    if not data["sectors"]:
        missing.append("板块")
    if not data["stocks"]:
        missing.append("个股")

    if missing:
        print(f"\n[WARN] 以下数据缺失: {', '.join(missing)}")
        print(f"[HINT] 生成模板: python tools/fetch_market_data.py --date {args.date} --template")


if __name__ == "__main__":
    main()
