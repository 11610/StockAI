#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Search Counter - 搜索计数器
用途：自动统计每次分析任务的联网搜索次数，满足Gate 1"搜索次数>=15次"的要求

使用方法：
1. 将本脚本放在项目根目录
2. 在分析报告开头运行：python tools/data_quality/search_counter.py --start
3. 在分析报告结束时运行：python tools/data_quality/search_counter.py --end --report "报告名称"
4. 脚本会自动输出搜索统计结果

作者：Kimi Code CLI
日期：2026-05-29
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path

# 配置文件路径
CONFIG_PATH = Path(__file__).parent / "search_counter_config.json"
LOG_PATH = Path(__file__).parent / "search_counter_log.jsonl"


def load_config():
    """加载配置"""
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"sessions": [], "current_session": None}


def save_config(config):
    """保存配置"""
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def log_event(event_type, data):
    """记录事件到日志"""
    with open(LOG_PATH, 'a', encoding='utf-8') as f:
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "type": event_type,
            "data": data
        }
        f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')


def start_session(report_name=""):
    """开始新的统计会话"""
    config = load_config()
    session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    session = {
        "id": session_id,
        "report_name": report_name,
        "start_time": datetime.now().isoformat(),
        "end_time": None,
        "search_count": 0,
        "search_details": [],
        "status": "running"
    }
    config["current_session"] = session
    save_config(config)
    log_event("session_start", {"session_id": session_id, "report_name": report_name})
    print(f"✅ 搜索计数器已启动")
    print(f"   会话ID: {session_id}")
    print(f"   报告名称: {report_name or '未命名'}")
    print(f"   提示：请在每次SearchWeb调用后运行 --increment 进行计数")
    return session_id


def increment_search(query="", source=""):
    """增加搜索计数"""
    config = load_config()
    session = config.get("current_session")
    
    if not session or session.get("status") != "running":
        print("⚠️ 没有正在运行的会话，请先运行 --start")
        return False
    
    session["search_count"] += 1
    session["search_details"].append({
        "index": session["search_count"],
        "query": query,
        "source": source,
        "timestamp": datetime.now().isoformat()
    })
    
    save_config(config)
    log_event("search_increment", {
        "session_id": session["id"],
        "query": query,
        "source": source,
        "count": session["search_count"]
    })
    print(f"🔍 搜索计数: {session['search_count']} | 查询: {query[:50]}...")
    return True


def end_session():
    """结束统计会话并输出报告"""
    config = load_config()
    session = config.get("current_session")
    
    if not session:
        print("⚠️ 没有正在运行的会话")
        return
    
    session["end_time"] = datetime.now().isoformat()
    session["status"] = "completed"
    
    # 移动到历史会话
    config["sessions"].append(session)
    config["current_session"] = None
    save_config(config)
    
    log_event("session_end", {
        "session_id": session["id"],
        "search_count": session["search_count"]
    })
    
    # 输出统计报告
    print("\n" + "="*60)
    print("📊 搜索计数统计报告")
    print("="*60)
    print(f"报告名称: {session.get('report_name', '未命名')}")
    print(f"会话ID: {session['id']}")
    print(f"开始时间: {session['start_time']}")
    print(f"结束时间: {session['end_time']}")
    print(f"总搜索次数: {session['search_count']}")
    print("-"*60)
    
    # Gate 1检查
    if session['search_count'] >= 15:
        print(f"✅ Gate 1通过: 搜索次数 {session['search_count']} >= 15")
    elif session['search_count'] >= 10:
        print(f"⚠️ Gate 1警告: 搜索次数 {session['search_count']} (建议>=15)")
    else:
        print(f"❌ Gate 1未通过: 搜索次数 {session['search_count']} < 10，严重不足!")
    
    print("-"*60)
    print("搜索详情:")
    for detail in session['search_details']:
        print(f"  [{detail['index']:3d}] {detail['query'][:60]}...")
    print("="*60)
    
    return session['search_count']


def show_history(limit=10):
    """显示历史会话"""
    config = load_config()
    sessions = config.get("sessions", [])
    
    if not sessions:
        print("暂无历史会话")
        return
    
    print(f"\n📋 最近{limit}次会话历史:")
    print("-"*80)
    print(f"{'时间':<20} {'报告':<30} {'搜索次数':<10} {'状态':<10}")
    print("-"*80)
    
    for session in sessions[-limit:]:
        time_str = session['start_time'][:16] if session.get('start_time') else 'N/A'
        name = session.get('report_name', '未命名')[:28]
        count = str(session.get('search_count', 0))
        status = session.get('status', 'unknown')
        print(f"{time_str:<20} {name:<30} {count:<10} {status:<10}")
    
    print("-"*80)


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("""
搜索计数器 (Search Counter)

用法:
  python search_counter.py --start [--report "报告名称"]   开始新会话
  python search_counter.py --increment [--query "查询内容"]  增加计数
  python search_counter.py --end                              结束会话并输出报告
  python search_counter.py --history [--limit N]              显示历史会话

示例:
  python search_counter.py --start --report "海螺水泥估值报告"
  python search_counter.py --increment --query "海螺水泥2025年年报"
  python search_counter.py --increment --query "水泥行业2026年产能利用率"
  python search_counter.py --end
        """)
        return
    
    command = sys.argv[1]
    
    if command == "--start":
        report_name = ""
        if "--report" in sys.argv:
            idx = sys.argv.index("--report")
            if idx + 1 < len(sys.argv):
                report_name = sys.argv[idx + 1]
        start_session(report_name)
    
    elif command == "--increment":
        query = ""
        if "--query" in sys.argv:
            idx = sys.argv.index("--query")
            if idx + 1 < len(sys.argv):
                query = sys.argv[idx + 1]
        increment_search(query)
    
    elif command == "--end":
        end_session()
    
    elif command == "--history":
        limit = 10
        if "--limit" in sys.argv:
            idx = sys.argv.index("--limit")
            if idx + 1 < len(sys.argv):
                limit = int(sys.argv[idx + 1])
        show_history(limit)
    
    else:
        print(f"未知命令: {command}")
        print("请使用 --start, --increment, --end 或 --history")


if __name__ == "__main__":
    main()
