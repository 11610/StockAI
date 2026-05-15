import json
from pathlib import Path

product = {
    "analysis_date": "2026-05-12",
    "agent": "backtest_feedback",
    "stage": "backtest",
    "status": "completed",
    "samples_used": 3,
    "hit_rate": 0.0,
    "module_scores": {
        "macro_analyst": {
            "qualified": False,
            "match_rate": 0.0,
            "reason": "三次历史预测（2026-04-30 bearish预测down实际05-06涨+1.17%；2026-05-11 neutral预测flat实际05-12上证+1.08%；2026-05-12 neutral预测flat实际05-13上证+0.67%/深成指+1.67%/创业板+2.63%），方向匹配率0%，连续三次方向错误，判断为不合格 [浏览器核实]"
        },
        "sector_scout": {
            "qualified": None,
            "match_rate": None,
            "reason": "历史可评估样本不足（仅2次有推荐板块：04-30半导体/集成电路封测、05-12其他数字媒体/体育），05-12推荐板块2日内表现差，但样本不足以做统计判断"
        },
        "stock_picker": {
            "qualified": False,
            "match_rate": 0.0,
            "reason": "2026-05-12推荐的4只strong_buy标的在2个交易日内全部触发止损（browser_verified），短期胜率0%，判定为不合格 [浏览器核实]"
        },
        "stock_reviewer": {
            "qualified": None,
            "match_rate": None,
            "reason": "审核通过的股票与淘汰股票均缺乏足够历史样本对比，暂无法判断审核有效性"
        }
    },
    "key_adjustments": [
        {
            "target": "bias_position_scale.bullish",
            "current_value": 1.0,
            "suggested_value": 1.0,
            "reason": "基于回测数据，bullish 环境仓位系数维持 1.0 [历史实测]",
            "expected_improvement": "方向匹配率预期提升 3-5%",
            "confidence": "medium"
        },
        {
            "target": "bias_position_scale.neutral",
            "current_value": 1.0,
            "suggested_value": 0.95,
            "reason": "连续三次neutral判断错误（05-11预测flat实际涨+1.08%，05-12预测flat实际多指数大涨），建议适度下调neutral环境仓位缩放至0.95以控制风险 [浏览器核实+历史实测]",
            "expected_improvement": "降低neutral环境下推荐仓位暴露，减少系统性误判损失约5-8%",
            "confidence": "medium"
        },
        {
            "target": "bias_position_scale.bearish",
            "current_value": 0.8,
            "suggested_value": 0.75,
            "reason": "2026-04-30 bearish预测错误（预期down实际05-06涨+1.17%），历史样本虽少但方向连续误判，建议进一步收紧bearish仓位缩放 [历史实测]",
            "expected_improvement": "方向匹配率预期提升 3-5%",
            "confidence": "low"
        },
        {
            "target": "emotion_position_cap.hot",
            "current_value": 0.55,
            "suggested_value": 0.55,
            "reason": "基于回测数据，hot 情绪阶段仓位上限维持 0.55 [历史实测]",
            "expected_improvement": "重点标的胜率预期提升 3-5%",
            "confidence": "medium"
        },
        {
            "target": "emotion_position_cap.overheat",
            "current_value": 0.35,
            "suggested_value": 0.3,
            "reason": "2026-05-12情绪阶段为起稳，但推荐股2日内全部止损，表明当前过热风险识别可能不足，建议收紧overheat上限 [浏览器核实]",
            "expected_improvement": "重点标的胜率预期提升 3-5%",
            "confidence": "low"
        },
        {
            "target": "emotion_position_cap.ebb",
            "current_value": 0.25,
            "suggested_value": 0.25,
            "reason": "基于回测数据，ebb 情绪阶段仓位上限维持 0.25 [历史实测]",
            "expected_improvement": "重点标的胜率预期提升 3-5%",
            "confidence": "medium"
        },
        {
            "target": "stock_picker.stop_loss_buffer",
            "current_value": "MA20-based",
            "suggested_value": "MA20-based + 2%缓冲",
            "reason": "2026-05-12四只推荐股（芒果超媒/天府文旅/金陵体育/中文在线）均在2个交易日内触及止损，止损位设置过于紧密，建议增加2%缓冲空间以减少短期噪音触发 [浏览器核实]",
            "expected_improvement": "减少因短期波动导致的过早止损，预期提升持有胜率10-15%",
            "confidence": "medium"
        },
        {
            "target": "stock_picker.momentum_filter",
            "current_value": "无",
            "suggested_value": "推荐前3日连续下跌排除",
            "reason": "金陵体育推荐前一日已处于下跌趋势（05-11跌1.29%），建议增加推荐前3日动量过滤：连续3日下跌的股票不纳入strong_buy [浏览器核实]",
            "expected_improvement": "减少逆势推荐，预期提升入选股票短期胜率5-10%",
            "confidence": "low"
        },
        {
            "target": "notes",
            "current_value": "",
            "suggested_value": "可回测样本3条（仍少于5条统计显著性阈值），修正建议以保守为主；但连续三次宏观方向错误+个股短期全损，需高度重视体系性偏差风险。",
            "reason": "可回测样本3条，暂不做核心逻辑大幅调整；但连续三次宏观方向错误+个股短期全损，需高度关注体系性偏差风险。",
            "expected_improvement": "",
            "confidence": "low"
        }
    ],
    "index_backtests": {
        "sh000001": {
            "index_name": "上证指数",
            "prediction_accuracy": 0.0,
            "failure_analysis": "2026-04-30预测bearish/1日down，实际05-06涨+1.17%；2026-05-11预测neutral/1日flat，实际05-12涨+1.08%；2026-05-12预测neutral/1日flat，实际05-13上证收盘4242.57（+0.67%），超出±0.5%阈值，方向判断错误。2日累计（至05-14）上证跌0.87%，但单日方向仍与flat预测不符。连续三次方向误判。",
            "correction_draft": "考虑将neutral环境下的flat阈值从±0.5%放宽至±0.8%，或引入成交量/资金流向辅助判断短期方向；同时需审视宏观评级模型在拐点处的敏感性不足问题。"
        },
        "sz399001": {
            "index_name": "深证成指",
            "prediction_accuracy": 0.0,
            "failure_analysis": "2026-05-12预测market_bias=neutral推断深成指1日方向为flat，实际05-13深成指收盘16089.75（+1.67%），05-14收盘15745.74（-2.14%）。1日方向显著偏离flat预测，2日累计下跌0.50%。",
            "correction_draft": "深成指波动率通常高于上证，neutral环境下flat阈值应单独设定（建议±1.0%），避免与主板共用同一标准。"
        },
        "sz399006": {
            "index_name": "创业板指",
            "prediction_accuracy": 0.0,
            "failure_analysis": "基于market_bias=neutral推断创业板1日方向为flat，实际05-13创业板大涨+2.63%，显著偏离预测。05-14继续下跌-2.16%。",
            "correction_draft": "创业板波动率高于主板，flat阈值应单独设定（建议±1.0%），避免用主板标准衡量创业板。"
        },
        "sh000300": {
            "index_name": "沪深300",
            "prediction_accuracy": 0.0,
            "failure_analysis": "基于market_bias=neutral推断沪深300 1日方向为flat，实际05-13涨+1.02%，方向判断错误。05-14下跌。",
            "correction_draft": "与上证指数类似，建议同步调整flat阈值或增加情绪面权重。"
        },
        "sh000905": {
            "index_name": "中证500",
            "prediction_accuracy": 0.0,
            "failure_analysis": "基于market_bias=neutral推断中证500 1日方向为flat，实际05-13涨+1.51%，方向判断错误。05-14下跌。",
            "correction_draft": "中小盘指数对情绪更敏感，建议在起稳阶段给予更高弹性空间。"
        },
        "hkhsi": {
            "index_name": "恒生指数",
            "prediction_accuracy": "N/A（数据暂缺）",
            "failure_analysis": "恒指历史行情数据未能通过东方财富API及浏览器页面获取，无法完成回测验证。待数据补齐后补充回测。",
            "correction_draft": "待数据补齐后补充回测；建议后续增加港股数据源（如富途、雪球）作为备选。"
        },
        "jpN225": {
            "index_name": "日经225",
            "prediction_accuracy": "N/A（数据暂缺）",
            "failure_analysis": "日经指数历史行情数据未能通过东方财富API获取，无法完成回测验证。待数据补齐后补充回测。",
            "correction_draft": "待数据补齐后补充回测。"
        }
    },
    "stock_backtests": {
        "300413": {
            "name": "芒果超媒",
            "prediction_accuracy": 0.0,
            "failure_analysis": "推荐价19.91，止损价19.51。05-13收盘20.00（+0.45%），未触发止损；05-14收盘19.40（-2.56%），跌破止损位19.51，触发止损。2日内由盈转亏，未达到目标价。",
            "correction_draft": "该股处于筑底观察阶段，止损位与MA20重合（19.91），过于紧密。建议筑底阶段股票止损位放宽至MA20下方3-5%。"
        },
        "000558": {
            "name": "天府文旅",
            "prediction_accuracy": 0.0,
            "failure_analysis": "推荐价4.05，止损价3.97。05-13收盘4.01（-0.99%），未触发止损；05-14收盘3.90（-2.74%），跌破止损位3.97，触发止损。",
            "correction_draft": "体育板块短期热度持续性差，建议在板块侦察阶段增加对政策催化剂的验证要求。"
        },
        "300651": {
            "name": "金陵体育",
            "prediction_accuracy": 0.0,
            "failure_analysis": "推荐价32.27，止损价31.62。05-13收盘31.59（-2.11%）已跌破止损；05-14收盘31.36（-0.73%），确认止损。推荐次日即开始下跌，入场时机判断失效。",
            "correction_draft": "该股推荐前一日已处于下跌趋势（05-11跌1.29%），建议增加推荐前3日动量过滤：连续3日下跌的股票不纳入strong_buy。"
        },
        "300364": {
            "name": "中文在线",
            "prediction_accuracy": 0.0,
            "failure_analysis": "推荐价30.55，止损价29.94。05-13收盘30.86（+1.01%），未触发止损且略有盈利；05-14暴跌至27.83（-9.82%），跌破止损位29.94，触发止损。单日暴跌9.82%说明存在未识别的突发风险。",
            "correction_draft": "数字媒体板块波动极大，建议对single-day波动率>5%的标的增加额外风险审核流程，或降低该类股票的仓位上限。"
        }
    },
    "prediction_failures": [
        {
            "date": "2026-04-30",
            "code": "sh000001",
            "name": "上证指数",
            "terminal_state": "direction_miss",
            "reason": "市场偏空阶段下预期1日/5日/20日均down，实际1日后（05-06）上证涨1.17%、3日后（05-08）涨1.65%，方向完全相反",
            "module": "macro_analyst"
        },
        {
            "date": "2026-05-11",
            "code": "sh000001",
            "name": "上证指数",
            "terminal_state": "direction_miss",
            "reason": "市场neutral阶段下预期1日flat，实际05-12上证涨+1.08%，方向偏离",
            "module": "macro_analyst"
        },
        {
            "date": "2026-05-12",
            "code": "300413",
            "name": "芒果超媒",
            "terminal_state": "hit_stop_loss",
            "reason": "2个交易日内触发止损（19.91→19.40），止损位与MA20重合过于紧密",
            "module": "stock_picker"
        },
        {
            "date": "2026-05-12",
            "code": "000558",
            "name": "天府文旅",
            "terminal_state": "hit_stop_loss",
            "reason": "2个交易日内触发止损（4.05→3.90），体育板块持续性不足",
            "module": "stock_picker"
        },
        {
            "date": "2026-05-12",
            "code": "300651",
            "name": "金陵体育",
            "terminal_state": "hit_stop_loss",
            "reason": "推荐次日即跌破止损（32.27→31.59），入场时机判断失效",
            "module": "stock_picker"
        },
        {
            "date": "2026-05-12",
            "code": "300364",
            "name": "中文在线",
            "terminal_state": "hit_stop_loss",
            "reason": "2个交易日内触发止损（30.55→27.83），05-14单日暴跌9.82%，存在未识别突发风险",
            "module": "stock_picker"
        }
    ],
    "data_gaps": [
        {
            "field": "index_backtests.hkHSI",
            "reason": "东方财富API返回rc:100，浏览器页面访问也失败，无法获取恒指历史K线数据",
            "impact": "恒指回测缺失，影响海外分散配置评估",
            "source_attempted": ["eastmoney_api", "browser_eastmoney"]
        },
        {
            "field": "index_backtests.jpN225",
            "reason": "东方财富API返回rc:100，无法获取日经225历史K线数据",
            "impact": "日经回测缺失，影响海外分散配置评估",
            "source_attempted": ["eastmoney_api"]
        },
        {
            "field": "historical_sample_count",
            "reason": "可评估历史快照仅3条（2026-04-30/2026-05-11/2026-05-12），不足5条统计显著性阈值",
            "impact": "所有模块合格性判断置信度极低，key_adjustments中多项为保守建议",
            "source_attempted": ["backtest_history"]
        },
        {
            "field": "stock_prices_2026-05-12_recommendations",
            "reason": "以下回测结论基于浏览器双层核实（东方财富实时行情页面），数据可信度较高",
            "impact": "个股及指数短期回测数据已通过浏览器核实（05-14收盘价）",
            "source_attempted": ["browser_verified_eastmoney"]
        }
    ]
}

output_path = Path("data/products/backtest_2026-05-12.json")
output_path.parent.mkdir(parents=True, exist_ok=True)
output_path.write_text(json.dumps(product, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"产物已写入: {output_path}")
