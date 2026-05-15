"""每日分析快照构建与反馈修正管道。"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import akshare as ak

from analysis.ultimate_strategy import MacroFilter

try:
    from analysis.cycle_analyzer_v2 import cycle_analyzer_v2
except Exception:
    class _CycleAnalyzerFallback:
        def determine_cycle_phase(self) -> Dict[str, Any]:
            return {
                "phase": "unknown",
                "phase_name": "未知",
                "score": 50.0,
                "position_range": [0.3, 0.3],
                "confidence": 0.0,
                "suggestion": "周期分析模块缺失，使用保守 fallback",
                "signal_scores": {},
                "updated_at": None,
            }

    cycle_analyzer_v2 = _CycleAnalyzerFallback()

try:
    from data.cache import cache_manager
except Exception:
    class _CacheManagerFallback:
        def get_latest_trade_signals(self, limit: int = 64) -> List[Dict[str, Any]]:
            del limit
            return []

    cache_manager = _CacheManagerFallback()

# trading/ 目录已移除（AGENTS.md 禁止引用），保留内联 fallback 确保主流程不中断
RiskAlert = Any  # type: ignore[assignment]
TradingSignal = Any  # type: ignore[assignment]


class _RiskControllerFallback:
    def check_all_risks(self) -> List[Any]:
        return []


class _SignalGeneratorFallback:
    def get_signal_summary(self) -> Dict[str, Any]:
        return {
            "total_count": 0,
            "signal_counts": {
                "strong_buy": 0,
                "buy": 0,
                "hold": 0,
                "reduce": 0,
                "sell": 0,
            },
            "cycle_phase": None,
            "cycle_phase_name": None,
            "suggested_total_position": [0.3, 0.3],
            "signals": [],
            "top_buys": [],
            "updated_at": None,
            "source": "fallback_empty",
        }


risk_controller = _RiskControllerFallback()
signal_generator = _SignalGeneratorFallback()


ROOT_DIR = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT_DIR / "backtest" / "results"
DAILY_ANALYSIS_DIR = RESULTS_DIR / "daily_analysis"
DAILY_FEEDBACK_DIR = RESULTS_DIR / "daily_feedback"
FEEDBACK_ADJUSTMENTS_PATH = DAILY_FEEDBACK_DIR / "feedback_adjustments.json"
REPORT_HTML_SUFFIX = "-report.html"
REPORT_PDF_SUFFIX = "-report.pdf"
LATEST_REPORT_HTML_NAME = "latest-report.html"
LATEST_REPORT_PDF_NAME = "latest-report.pdf"

DEFAULT_FEEDBACK_ADJUSTMENTS = {
    "bias_position_scale": {
        "bullish": 1.0,
        "neutral": 1.0,
        "bearish": 0.8,
    },
    "emotion_position_cap": {
        "hot": 0.55,
        "overheat": 0.35,
        "ebb": 0.25,
    },
    "notes": [],
}

_PRICE_CACHE: Dict[tuple[str, str], Optional[float]] = {}
DEFAULT_EXPECTED_RETURN_PCT_BY_SIGNAL = {
    "strong_buy": 8.0,
    "buy": 5.0,
    "hold": 2.0,
}

# === 信号偏向计算权重 ===
SIGNAL_BIAS_STRONG_BUY_MULTIPLIER = 2
SIGNAL_BIAS_SELL_MULTIPLIER = 2

# === 周期阶段评分 ===
PHASE_SCORE_BOTTOM = 80
PHASE_SCORE_RECOVERY = 65
PHASE_SCORE_BOOM = 45
PHASE_SCORE_RECESSION = 20
PHASE_SCORE_DEFAULT = 50

# === 宏观复合分权重 ===
MACRO_COMPOSITE_ALPHA_WEIGHT = 45
MACRO_COMPOSITE_BULLISH_WEIGHT = 25
MACRO_COMPOSITE_PHASE_WEIGHT = 0.2
MACRO_COMPOSITE_SIGNAL_BIAS_MULTIPLIER = 3.0
MACRO_COMPOSITE_SIGNAL_BIAS_CAP = 10.0

# === 宏观判断阈值 ===
MACRO_BULLISH_THRESHOLD = 63.0
MACRO_BEARISH_THRESHOLD = 42.0


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _json_default(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _display_value(value: Any) -> str:
    if value is None:
        return "-"
    text = str(value)
    if text.lower() == "nan":
        return "-"
    return text


def _derive_report_paths(analysis_date: str) -> Dict[str, Path]:
    return {
        "html": DAILY_ANALYSIS_DIR / f"{analysis_date}{REPORT_HTML_SUFFIX}",
        "pdf": DAILY_ANALYSIS_DIR / f"{analysis_date}{REPORT_PDF_SUFFIX}",
        "latest_html": DAILY_ANALYSIS_DIR / LATEST_REPORT_HTML_NAME,
        "latest_pdf": DAILY_ANALYSIS_DIR / LATEST_REPORT_PDF_NAME,
    }


def _render_html_list(items: List[str]) -> str:
    if not items:
        return "<p class=\"empty\">无</p>"
    rendered = "".join(f"<li>{html.escape(str(item))}</li>" for item in items)
    return f"<ul>{rendered}</ul>"


def _render_recommendation_rows(recommendations: List[Dict[str, Any]]) -> str:
    if not recommendations:
        return "<p class=\"empty\">无推荐记录</p>"

    rows: List[str] = []
    for recommendation in recommendations:
        rows.append(
            "<tr>"
            f"<td>{html.escape(_display_value(recommendation.get('code')))}</td>"
            f"<td>{html.escape(_display_value(recommendation.get('name')))}</td>"
            f"<td>{html.escape(_display_value(recommendation.get('signal')))}</td>"
            f"<td>{html.escape(_display_value(recommendation.get('discovery_price')))}</td>"
            f"<td>{html.escape(_display_value(recommendation.get('target_price')))}</td>"
            f"<td>{html.escape(_display_value(recommendation.get('stop_loss_price')))}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>代码</th><th>名称</th><th>信号</th><th>发现价</th><th>目标价</th><th>止损价</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def _render_reconciliation_rows(source_reconciliation: Dict[str, Any]) -> str:
    if not source_reconciliation:
        return ""

    rows: List[str] = []
    for key, value in source_reconciliation.items():
        if isinstance(value, dict):
            detail = "<br>".join(
                f"<strong>{html.escape(str(sub_key))}</strong>: {html.escape(_display_value(sub_value))}"
                for sub_key, sub_value in value.items()
            )
        else:
            detail = html.escape(_display_value(value))
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(key))}</td>"
            f"<td>{detail}</td>"
            "</tr>"
        )
    return (
        "<section><h2>来源对账</h2><table><thead><tr><th>项目</th><th>内容</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></section>"
    )


def _render_daily_analysis_report_html(snapshot: Dict[str, Any]) -> str:
    analysis_date = _display_value(snapshot.get("analysis_date"))
    generated_at = _display_value(snapshot.get("generated_at"))
    macro = snapshot.get("macro", {})
    macro_details = macro.get("details", {})
    cycle = snapshot.get("cycle", {})
    signals = snapshot.get("signals", {})
    risk = snapshot.get("risk", {})
    forecast = snapshot.get("forecast", {})
    feedback_context = snapshot.get("feedback_context", {})
    router_report = snapshot.get("router_report", {}) if isinstance(snapshot.get("router_report"), dict) else {}
    source_reconciliation = router_report.get("source_reconciliation", {}) if isinstance(router_report.get("source_reconciliation"), dict) else {}
    rendered_lines = "\n".join(render_snapshot_lines(snapshot))
    recommendations = snapshot.get("recommendations") if isinstance(snapshot.get("recommendations"), list) else []
    top_buys = signals.get("top_buys") if isinstance(signals.get("top_buys"), list) else []
    top_buy_labels = [
        f"{_display_value(signal.get('code'))} {_display_value(signal.get('name'))}"
        for signal in top_buys
    ]

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(analysis_date)} A股每日行情分析日报</title>
  <style>
    :root {{
      --bg: #f4f0e7;
      --paper: #fffdf9;
      --ink: #182126;
      --muted: #59646b;
      --line: #d9cfba;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: linear-gradient(180deg, #eee5d2 0%, #f8f5ee 100%); color: var(--ink); font-family: "Microsoft YaHei", "PingFang SC", sans-serif; line-height: 1.65; }}
    .page {{ width: 210mm; min-height: 297mm; margin: 0 auto; background: var(--paper); padding: 16mm 15mm 18mm; }}
    .hero {{ border: 1px solid var(--line); padding: 14px 16px; background: radial-gradient(circle at top right, #f2ece0 0%, #fffdf9 70%); }}
    h1, h2, p {{ margin: 0; }}
    h1 {{ font-size: 26px; letter-spacing: 1px; }}
    .subtitle {{ margin-top: 6px; color: var(--muted); font-size: 14px; }}
    section {{ margin-top: 18px; border-top: 1px solid var(--line); padding-top: 12px; }}
    h2 {{ font-size: 18px; margin-bottom: 10px; }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
    .card {{ border: 1px solid var(--line); padding: 10px 12px; background: #fffefa; }}
    .label {{ color: var(--muted); font-size: 12px; margin-bottom: 4px; }}
    .value {{ font-size: 20px; font-weight: 700; }}
    .note {{ color: var(--muted); font-size: 12px; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 8px; }}
    th, td {{ border: 1px solid var(--line); padding: 8px 9px; text-align: left; vertical-align: top; }}
    th {{ background: #f3ede0; font-weight: 700; }}
    ul {{ margin: 8px 0 0 18px; padding: 0; }}
    li {{ margin: 4px 0; }}
    .empty {{ color: var(--muted); }}
    pre {{ margin: 0; white-space: pre-wrap; word-break: break-word; background: #f8f4ea; border: 1px solid var(--line); padding: 12px; font-family: "Consolas", "Courier New", monospace; font-size: 12px; }}
  </style>
</head>
<body>
  <div class="page">
    <div class="hero">
      <h1>{html.escape(analysis_date)} A股每日行情分析日报</h1>
      <p class="subtitle">自动导出时间：{html.escape(generated_at)} | 保存快照后固定生成 HTML/PDF</p>
    </div>

    <section>
      <h2>概览</h2>
      <div class="grid">
        <div class="card">
          <div class="label">宏观评级 / 情绪阶段</div>
          <div class="value">{html.escape(_display_value(router_report.get('macro', {}).get('macro_rating')))} / {html.escape(_display_value(macro.get('emotion_stage')))}</div>
          <div class="note">alpha={html.escape(_display_value(macro.get('alpha')))}，牛市概率={html.escape(_display_value(macro.get('bullish_prob')))}</div>
        </div>
        <div class="card">
          <div class="label">市场偏向 / 建议仓位</div>
          <div class="value">{html.escape(_display_value(forecast.get('market_bias')))} / {html.escape(_display_value(forecast.get('suggested_position_corrected')))}</div>
          <div class="note">原始={html.escape(_display_value(forecast.get('suggested_position_base')))}，修正说明见下文</div>
        </div>
        <div class="card">
          <div class="label">指数快照</div>
          <div class="value">{html.escape(_display_value(macro_details.get('sh_index_realtime')))} / {html.escape(_display_value(macro_details.get('sh_index_pct')))}%</div>
          <div class="note">来源：{html.escape(_display_value(macro_details.get('index_data_source')))}</div>
        </div>
        <div class="card">
          <div class="label">融资余额 / 收盘宽度</div>
          <div class="value">{html.escape(_display_value(macro_details.get('financing_balance_bn') or macro_details.get('margin_total_bn')))} / {html.escape(_display_value(macro_details.get('zt_count')))}-{html.escape(_display_value(macro_details.get('dt_count')))}</div>
          <div class="note">融资日期：{html.escape(_display_value(macro_details.get('financing_balance_trade_date')))}；封板池：{html.escape(_display_value(macro_details.get('sealed_zt_count')))} / {html.escape(_display_value(macro_details.get('sealed_dt_count')))}</div>
        </div>
      </div>
    </section>

    <section>
      <h2>快照摘要</h2>
      <pre>{html.escape(rendered_lines)}</pre>
    </section>

    <section>
      <h2>关键信息</h2>
      <table>
        <thead><tr><th>项目</th><th>内容</th></tr></thead>
        <tbody>
          <tr><td>周期阶段</td><td>{html.escape(_display_value(cycle.get('phase_name')))} / score={html.escape(_display_value(cycle.get('score')))}</td></tr>
          <tr><td>信号统计</td><td>总信号 {html.escape(_display_value(signals.get('total_count')))}；买入类 {html.escape(_display_value((signals.get('signal_counts', {}).get('strong_buy', 0) + signals.get('signal_counts', {}).get('buy', 0)) if isinstance(signals.get('signal_counts'), dict) else 0))}</td></tr>
          <tr><td>关注标的</td><td>{html.escape(', '.join(forecast.get('focus_codes', [])) if isinstance(forecast.get('focus_codes'), list) and forecast.get('focus_codes') else '无')}</td></tr>
          <tr><td>风险预警</td><td>{html.escape(_display_value(risk.get('total_alerts')))} 条；critical={html.escape(_display_value(risk.get('critical_count')))}，warning={html.escape(_display_value(risk.get('warning_count')))}</td></tr>
          <tr><td>反馈上下文</td><td>samples={html.escape(_display_value(feedback_context.get('samples_used')))}；notes={html.escape(' | '.join(feedback_context.get('notes', [])) if isinstance(feedback_context.get('notes'), list) and feedback_context.get('notes') else '无')}</td></tr>
        </tbody>
      </table>
    </section>

    <section>
      <h2>推荐记录</h2>
      {_render_recommendation_rows(recommendations)}
      <div class="note">Top buys：{html.escape('，'.join(top_buy_labels) if top_buy_labels else '无')}</div>
    </section>

    {_render_reconciliation_rows(source_reconciliation)}

    <section>
      <h2>修正说明</h2>
      {_render_html_list([str(note) for note in forecast.get('correction_notes', [])] if isinstance(forecast.get('correction_notes'), list) else [])}
    </section>
  </div>
</body>
</html>
"""


def _resolve_pdf_browser() -> Optional[Path]:
    candidates: List[Path] = []
    for binary_name in ("msedge.exe", "chrome.exe", "msedge", "chrome"):
        resolved = shutil.which(binary_name)
        if resolved:
            candidates.append(Path(resolved))

    candidates.extend(
        [
            Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        ]
    )

    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _export_pdf_report(html_path: Path, pdf_path: Path) -> bool:
    # 方案1：本地 headless 浏览器（Edge/Chrome）
    browser_path = _resolve_pdf_browser()
    if browser_path is not None:
        command = [
            str(browser_path),
            "--headless",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--print-to-pdf={pdf_path}",
            html_path.resolve().as_uri(),
        ]
        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if completed.returncode == 0 and pdf_path.exists():
                return True
        except Exception:
            pass

    # 方案2：Playwright Python 降级（若已安装）
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(html_path.resolve().as_uri())
            page.pdf(path=str(pdf_path), format="A4", margin={"top": "10mm", "bottom": "10mm", "left": "10mm", "right": "10mm"})
            browser.close()
        if pdf_path.exists():
            return True
    except Exception:
        pass

    return False


def _write_daily_analysis_reports(snapshot: Dict[str, Any]) -> Dict[str, Path]:
    analysis_date = str(snapshot.get("analysis_date") or datetime.now().strftime("%Y-%m-%d"))
    paths = _derive_report_paths(analysis_date)
    html_payload = _render_daily_analysis_report_html(snapshot)

    paths["html"].write_text(html_payload, encoding="utf-8")
    paths["latest_html"].write_text(html_payload, encoding="utf-8")

    pdf_ok = _export_pdf_report(paths["html"], paths["pdf"])
    if pdf_ok:
        paths["latest_pdf"].write_bytes(paths["pdf"].read_bytes())
    elif paths["latest_pdf"].exists():
        paths["latest_pdf"].unlink()

    return paths


def _normalize_position_range(value: Any) -> List[float]:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return [_to_float(value[0]), _to_float(value[1])]
    numeric = _to_float(value, 0.0)
    return [numeric, numeric]


def _mid_position(position_range: List[float]) -> float:
    if not position_range:
        return 0.0
    return round(sum(position_range) / len(position_range), 4)


def _serialize_signal(signal: Any) -> Dict[str, Any]:
    """序列化交易信号。兼容 TradingSignal 对象和 dict 输入。"""
    if isinstance(signal, dict):
        return signal
    return {
        "code": getattr(signal, "code", ""),
        "name": getattr(signal, "name", ""),
        "signal": getattr(getattr(signal, "signal", None), "value", "hold"),
        "score": getattr(signal, "score", 0),
        "cycle_score": getattr(signal, "cycle_score", 0),
        "valuation_score": getattr(signal, "valuation_score", 0),
        "technical_score": getattr(signal, "technical_score", 0),
        "fundamental_score": getattr(signal, "fundamental_score", 0),
        "suggested_position": getattr(signal, "suggested_position", 0),
        "price": getattr(signal, "price", None),
        "reason": getattr(signal, "reason", ""),
        "details": getattr(signal, "details", {}),
        "created_at": getattr(signal, "created_at", None),
    }


def _get_stock_close_on_day(code: str, trade_day: str) -> Optional[float]:
    cache_key = (str(code), str(trade_day))
    if cache_key in _PRICE_CACHE:
        return _PRICE_CACHE[cache_key]

    normalized_day = str(trade_day).replace("-", "")
    try:
        hist = ak.stock_zh_a_hist(
            symbol=str(code),
            period="daily",
            start_date=normalized_day,
            end_date=normalized_day,
            adjust="qfq",
        )
    except Exception:
        _PRICE_CACHE[cache_key] = None
        return None

    if hist is None or hist.empty:
        _PRICE_CACHE[cache_key] = None
        return None

    close_column = "收盘" if "收盘" in hist.columns else "close" if "close" in hist.columns else None
    if close_column is None:
        _PRICE_CACHE[cache_key] = None
        return None

    close_value = _to_float(hist.iloc[-1].get(close_column), 0.0)
    result = round(close_value, 4) if close_value > 0 else None
    _PRICE_CACHE[cache_key] = result
    return result


def _build_valuation_analysis(signal: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "valuation_score": _to_float(signal.get("valuation_score"), 0.0),
        "technical_score": _to_float(signal.get("technical_score"), 0.0),
        "fundamental_score": _to_float(signal.get("fundamental_score"), 0.0),
        "cycle_score": _to_float(signal.get("cycle_score"), 0.0),
    }


def _get_expected_return_pct(signal: Dict[str, Any]) -> float:
    signal_name = str(signal.get("signal") or "buy").strip().lower()
    return DEFAULT_EXPECTED_RETURN_PCT_BY_SIGNAL.get(signal_name, DEFAULT_EXPECTED_RETURN_PCT_BY_SIGNAL["buy"])


def _enrich_top_buys(top_buys: List[Dict[str, Any]], analysis_date: str) -> List[Dict[str, Any]]:
    enriched: List[Dict[str, Any]] = []
    for signal in top_buys:
        existing_price = _to_float(signal.get("price"), 0.0)
        discovery_price = existing_price if existing_price > 0 else _get_stock_close_on_day(str(signal.get("code")), analysis_date)
        details = signal.get("details") if isinstance(signal.get("details"), dict) else {}
        expected_return_pct = _get_expected_return_pct(signal)
        enriched.append(
            {
                **signal,
                # discovery_price: 挖掘日收盘价，用于后续计算从挖掘日起的涨跌幅。
                "discovery_price": discovery_price,
                # expected_return_pct: 回测预期收益率规则，不是行情实时数据。
                "expected_return_pct": expected_return_pct,
                "target_price": details.get("target_price") or details.get("take_profit_price"),
                "stop_loss_price": details.get("stop_loss_price"),
                "valuation_analysis": _build_valuation_analysis(signal),
            }
        )
    return enriched


def _build_recommendation_records(top_buys: List[Dict[str, Any]], analysis_date: str, generated_at: str) -> List[Dict[str, Any]]:
    return [
        {
            "analysis_date": analysis_date,
            "created_at": signal.get("created_at") or generated_at,
            "code": signal.get("code"),
            "name": signal.get("name"),
            "signal": signal.get("signal"),
            "suggested_position": signal.get("suggested_position"),
            "discovery_price": signal.get("discovery_price"),
            "target_price": signal.get("target_price"),
            "stop_loss_price": signal.get("stop_loss_price"),
            "expected_return_pct": signal.get("expected_return_pct"),
            "reason": signal.get("reason"),
            "valuation_analysis": signal.get("valuation_analysis", {}),
        }
        for signal in top_buys
    ]


def _serialize_alert(alert: RiskAlert) -> Dict[str, Any]:
    return {
        "code": alert.code,
        "name": alert.name,
        "alert_type": alert.alert_type,
        "level": alert.level,
        "message": alert.message,
        "current_value": alert.current_value,
        "threshold": alert.threshold,
        "action_required": alert.action_required,
        "created_at": alert.created_at,
    }


def _build_cached_signal_summary() -> Dict[str, Any]:
    cached_rows = cache_manager.get_latest_trade_signals(limit=64)
    if not cached_rows:
        return {}

    latest_date = cached_rows[0].get("date")
    same_day_rows = [row for row in cached_rows if row.get("date") == latest_date]
    if not same_day_rows:
        return {}

    counts = {
        "strong_buy": 0,
        "buy": 0,
        "hold": 0,
        "reduce": 0,
        "sell": 0,
    }
    for row in same_day_rows:
        signal_name = str(row.get("signal", "")).strip()
        if signal_name in counts:
            counts[signal_name] += 1

    top_buy_rows = sorted(
        [row for row in same_day_rows if row.get("signal") in ("strong_buy", "buy")],
        key=lambda row: _to_float(row.get("score"), 0.0),
        reverse=True,
    )[:3]

    top_buys = [
        {
            "code": row.get("code"),
            "name": row.get("name") or row.get("code"),
            "signal": row.get("signal"),
            "score": _to_float(row.get("score"), 0.0),
            "cycle_score": _to_float(row.get("cycle_score"), 0.0),
            "valuation_score": _to_float(row.get("valuation_score"), 0.0),
            "technical_score": _to_float(row.get("technical_score"), 0.0),
            "fundamental_score": _to_float(row.get("fundamental_score"), 0.0),
            "suggested_position": _to_float(row.get("suggested_position"), 0.0),
            "price": None,
            "reason": row.get("reason"),
            "details": {
                "source": "sqlite_cache",
                "target_price": row.get("target_price") or row.get("take_profit_price"),
                "stop_loss_price": row.get("stop_loss_price"),
                "take_profit_price": row.get("take_profit_price"),
            },
            "created_at": row.get("created_at"),
        }
        for row in top_buy_rows
    ]

    return {
        "total_count": len(same_day_rows),
        "signal_counts": counts,
        "top_buys": top_buys,
        "updated_at": same_day_rows[0].get("created_at"),
        "source": "sqlite_cache",
    }


def load_feedback_adjustments() -> Dict[str, Any]:
    if not FEEDBACK_ADJUSTMENTS_PATH.exists():
        return {
            "generated_at": None,
            "samples_used": 0,
            "adjustments": json.loads(json.dumps(DEFAULT_FEEDBACK_ADJUSTMENTS)),
        }

    try:
        payload = json.loads(FEEDBACK_ADJUSTMENTS_PATH.read_text(encoding="utf-8"))
    except Exception:
        payload = {}

    adjustments = json.loads(json.dumps(DEFAULT_FEEDBACK_ADJUSTMENTS))
    adjustments.update(payload.get("adjustments", {}))
    return {
        "generated_at": payload.get("generated_at"),
        "samples_used": payload.get("samples_used", 0),
        "adjustments": adjustments,
    }


def _derive_market_bias(macro_result, cycle_result: Dict[str, Any], signal_summary: Dict[str, Any]) -> tuple[str, float]:
    counts = signal_summary.get("signal_counts", {})
    signal_bias = (
        counts.get("strong_buy", 0) * SIGNAL_BIAS_STRONG_BUY_MULTIPLIER
        + counts.get("buy", 0)
        - counts.get("reduce", 0)
        - counts.get("sell", 0) * SIGNAL_BIAS_SELL_MULTIPLIER
    )
    phase_score_map = {
        "bottom": PHASE_SCORE_BOTTOM,
        "recovery": PHASE_SCORE_RECOVERY,
        "boom": PHASE_SCORE_BOOM,
        "recession": PHASE_SCORE_RECESSION,
    }
    phase_score = phase_score_map.get(cycle_result.get("phase"), PHASE_SCORE_DEFAULT)
    composite = (
        _to_float(macro_result.alpha) * MACRO_COMPOSITE_ALPHA_WEIGHT
        + _to_float(macro_result.bullish_prob) * MACRO_COMPOSITE_BULLISH_WEIGHT
        + phase_score * MACRO_COMPOSITE_PHASE_WEIGHT
        + max(-MACRO_COMPOSITE_SIGNAL_BIAS_CAP, min(MACRO_COMPOSITE_SIGNAL_BIAS_CAP, signal_bias * MACRO_COMPOSITE_SIGNAL_BIAS_MULTIPLIER))
    )

    if composite >= MACRO_BULLISH_THRESHOLD:
        return "bullish", round(composite, 1)
    if composite <= MACRO_BEARISH_THRESHOLD:
        return "bearish", round(composite, 1)
    return "neutral", round(composite, 1)


def _apply_feedback_adjustments(
    base_position: float,
    market_bias: str,
    emotion_stage: str,
    feedback_bundle: Dict[str, Any],
) -> tuple[float, List[str]]:
    adjustments = feedback_bundle.get("adjustments", {})
    notes: List[str] = []

    scale_map = adjustments.get("bias_position_scale", {})
    scale = _to_float(scale_map.get(market_bias), 1.0)
    corrected = base_position * scale
    if abs(scale - 1.0) > 1e-6:
        notes.append(f"{market_bias} 仓位缩放已按回测修正为 x{scale:.2f}")

    cap_map = adjustments.get("emotion_position_cap", {})
    cap_value = cap_map.get(emotion_stage)
    if cap_value is not None:
        cap = _to_float(cap_value, 1.0)
        if corrected > cap:
            corrected = cap
            notes.append(f"{emotion_stage} 阶段仓位上限已回测修正为 {cap:.2f}")

    return round(max(0.0, min(1.0, corrected)), 2), notes


def build_daily_analysis_snapshot(now: datetime | None = None) -> Dict[str, Any]:
    now = now or datetime.now()
    errors: List[str] = []

    try:
        macro_result = MacroFilter().analyze()
    except Exception as exc:
        errors.append(f"macro_failed: {exc}")
        macro_result = type("MacroFallback", (), {
            "alpha": 0.3,
            "macro_score": 0.0,
            "liquidity_signals": 0,
            "emotion_stage": "unknown",
            "emotion_multiplier": 1.0,
            "bullish_prob": 0.3,
            "details": {"error": str(exc)},
        })()

    try:
        cycle_result = cycle_analyzer_v2.determine_cycle_phase()
    except Exception as exc:
        errors.append(f"cycle_failed: {exc}")
        cycle_result = {
            "phase": "unknown",
            "phase_name": "未知",
            "score": 50.0,
            "position_range": [0.3, 0.3],
            "confidence": 0.0,
            "suggestion": f"周期分析失败: {exc}",
            "signal_scores": {},
        }

    signal_summary = _build_cached_signal_summary()
    if signal_summary:
        signal_summary.setdefault("cycle_phase", cycle_result.get("phase"))
        signal_summary.setdefault("cycle_phase_name", cycle_result.get("phase_name"))
        signal_summary.setdefault("suggested_total_position", cycle_result.get("position_range", [0.3, 0.3]))
    else:
        try:
            signal_summary = signal_generator.get_signal_summary()
        except Exception as exc:
            errors.append(f"signal_failed: {exc}")
            signal_summary = {
                "total_count": 0,
                "signal_counts": {
                    "strong_buy": 0,
                    "buy": 0,
                    "hold": 0,
                    "reduce": 0,
                    "sell": 0,
                },
                "cycle_phase": cycle_result.get("phase"),
                "cycle_phase_name": cycle_result.get("phase_name"),
                "suggested_total_position": cycle_result.get("position_range", [0.3, 0.3]),
                "signals": [],
                "top_buys": [],
                "updated_at": now.isoformat(),
                "source": "fallback_empty",
            }

    try:
        alerts = risk_controller.check_all_risks()
    except Exception as exc:
        errors.append(f"risk_failed: {exc}")
        alerts = []

    position_range = _normalize_position_range(cycle_result.get("position_range"))
    base_position = round(_mid_position(position_range) * _to_float(getattr(macro_result, "alpha", 0.3), 0.3), 2)
    market_bias, bias_score = _derive_market_bias(macro_result, cycle_result, signal_summary)
    feedback_bundle = load_feedback_adjustments()
    corrected_position, correction_notes = _apply_feedback_adjustments(
        base_position=base_position,
        market_bias=market_bias,
        emotion_stage=getattr(macro_result, "emotion_stage", "unknown"),
        feedback_bundle=feedback_bundle,
    )

    analysis_date = now.strftime("%Y-%m-%d")
    top_buys = _enrich_top_buys([_serialize_signal(signal) for signal in signal_summary.get("top_buys", [])], analysis_date)
    serialized_alerts = [_serialize_alert(alert) for alert in alerts]
    focus_prices = {
        signal["code"]: signal.get("discovery_price")
        for signal in top_buys
        if signal.get("discovery_price") not in (None, 0)
    }
    recommendation_records = _build_recommendation_records(top_buys, analysis_date=analysis_date, generated_at=now.isoformat())

    direction_map = {
        "bullish": {"1": "up", "5": "up", "20": "up"},
        "neutral": {"1": "flat", "5": "flat", "20": "flat"},
        "bearish": {"1": "down", "5": "down", "20": "down"},
    }

    snapshot = {
        "analysis_date": analysis_date,
        "generated_at": now.isoformat(),
        "macro": {
            "alpha": getattr(macro_result, "alpha", 0.3),
            "macro_score": getattr(macro_result, "macro_score", 0.0),
            "liquidity_signals": getattr(macro_result, "liquidity_signals", 0),
            "emotion_stage": getattr(macro_result, "emotion_stage", "unknown"),
            "emotion_multiplier": getattr(macro_result, "emotion_multiplier", 1.0),
            "bullish_prob": getattr(macro_result, "bullish_prob", 0.3),
            "details": getattr(macro_result, "details", {}),
        },
        "cycle": {
            "phase": cycle_result.get("phase"),
            "phase_name": cycle_result.get("phase_name"),
            "score": cycle_result.get("score"),
            "confidence": cycle_result.get("confidence"),
            "position_range": position_range,
            "suggestion": cycle_result.get("suggestion"),
            "signal_scores": cycle_result.get("signal_scores", {}),
            "updated_at": cycle_result.get("updated_at"),
        },
        "signals": {
            "total_count": signal_summary.get("total_count", 0),
            "signal_counts": signal_summary.get("signal_counts", {}),
            "cycle_phase": signal_summary.get("cycle_phase"),
            "cycle_phase_name": signal_summary.get("cycle_phase_name"),
            "suggested_total_position": _normalize_position_range(signal_summary.get("suggested_total_position", position_range)),
            "top_buys": top_buys,
            "updated_at": signal_summary.get("updated_at", now.isoformat()),
            "source": signal_summary.get("source", "signal_generator"),
        },
        "risk": {
            "total_alerts": len(serialized_alerts),
            "critical_count": sum(1 for alert in serialized_alerts if alert.get("level") == "critical"),
            "warning_count": sum(1 for alert in serialized_alerts if alert.get("level") == "warning"),
            "alerts": serialized_alerts,
        },
        "forecast": {
            "market_bias": market_bias,
            "bias_score": bias_score,
            "expected_direction": direction_map[market_bias],
            "focus_codes": [signal["code"] for signal in top_buys],
            "benchmark_symbol": "sh000001",
            "suggested_position_base": base_position,
            "suggested_position_corrected": corrected_position,
            "correction_notes": correction_notes,
            "reference_prices": {
                "sh_index_realtime": getattr(macro_result, "details", {}).get("sh_index_realtime"),
                "focus_prices": focus_prices,
            },
        },
        "feedback_context": {
            "adjustments_generated_at": feedback_bundle.get("generated_at"),
            "samples_used": feedback_bundle.get("samples_used", 0),
            "notes": feedback_bundle.get("adjustments", {}).get("notes", []),
        },
        "recommendations": recommendation_records,
        "errors": errors,
    }
    return snapshot


def save_daily_analysis_snapshot(snapshot: Dict[str, Any]) -> Path:
    DAILY_ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    analysis_date = snapshot.get("analysis_date") or datetime.now().strftime("%Y-%m-%d")
    output_path = DAILY_ANALYSIS_DIR / f"{analysis_date}.json"
    payload = json.dumps(snapshot, ensure_ascii=False, indent=2, default=_json_default)
    output_path.write_text(payload, encoding="utf-8")
    (DAILY_ANALYSIS_DIR / "latest.json").write_text(payload, encoding="utf-8")
    _write_daily_analysis_reports(snapshot)
    return output_path


def load_daily_analysis_snapshots(limit: int | None = None) -> List[Dict[str, Any]]:
    if not DAILY_ANALYSIS_DIR.exists():
        return []

    files = sorted(
        [path for path in DAILY_ANALYSIS_DIR.glob("*.json") if path.name != "latest.json"],
        key=lambda path: path.stem,
    )
    if limit is not None:
        files = files[-limit:]

    snapshots: List[Dict[str, Any]] = []
    for path in files:
        try:
            snapshots.append(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            continue
    return snapshots


def render_snapshot_lines(snapshot: Dict[str, Any]) -> List[str]:
    macro = snapshot.get("macro", {})
    cycle = snapshot.get("cycle", {})
    signals = snapshot.get("signals", {})
    risk = snapshot.get("risk", {})
    forecast = snapshot.get("forecast", {})

    lines = [
        "=" * 80,
        f"A股每日行情分析总指挥 | {snapshot.get('generated_at', '').replace('T', ' ')[:19]}",
        "=" * 80,
        "\n[1/5] 宏观环境",
        f"评级系数(alpha): {macro.get('alpha')}",
        f"情绪阶段: {macro.get('emotion_stage')}",
        f"牛市概率: {macro.get('bullish_prob')}",
        f"指数数据源: {macro.get('details', {}).get('index_data_source')}",
        f"上证快照: {macro.get('details', {}).get('sh_index_realtime')}  涨跌幅: {macro.get('details', {}).get('sh_index_pct')}",
        f"融资余额(两市合计): {macro.get('details', {}).get('financing_balance_bn')}  日期: {macro.get('details', {}).get('financing_balance_trade_date')}",
        f"封板池计数(非收盘涨跌停复盘): {macro.get('details', {}).get('sealed_zt_count')} / {macro.get('details', {}).get('sealed_dt_count')}",
        "\n[2/5] 行业周期",
        f"阶段: {cycle.get('phase_name')}  评分: {cycle.get('score')}",
        f"建议仓位区间: {cycle.get('position_range')}",
        "\n[3/5] 交易信号",
        f"总信号数: {signals.get('total_count', 0)}  买入信号: {signals.get('signal_counts', {}).get('strong_buy', 0) + signals.get('signal_counts', {}).get('buy', 0)}",
        f"关注标的: {', '.join(forecast.get('focus_codes', [])) or '无'}",
        "\n[4/5] 风控审计",
        f"风险预警数: {risk.get('total_alerts', 0)}",
        "\n[5/5] 回测修正",
        f"市场偏向: {forecast.get('market_bias')}  评分: {forecast.get('bias_score')}",
        f"建议仓位(原始/修正): {forecast.get('suggested_position_base')} / {forecast.get('suggested_position_corrected')}",
    ]

    correction_notes = forecast.get("correction_notes", [])
    if correction_notes:
        lines.append("修正说明: " + " | ".join(correction_notes))

    if snapshot.get("errors"):
        lines.append("告警: " + " | ".join(snapshot["errors"]))

    lines.extend([
        "\n" + "=" * 80,
        "日报生成完成：分析快照已可用于未来回测验真与反馈修正。",
        "=" * 80,
    ])
    return lines
