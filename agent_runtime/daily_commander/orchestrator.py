"""Router串行调度器：强制模式B（Kimi CLI独立进程）

协调宏观→板块→个股→审核的串行独立Agent流程。

核心特征：
- 强制模式B：只能通过 Shell 启动 Kimi CLI 独立Agent进程
- 产物目录：项目根目录 data/ 下，不再写入 .github/process/
- 保活机制：每30秒写入心跳文件，防止长时间运行被系统kill
- 文件清理：启动时自动删除过期文件
- 上下文传递：通过 agent_input_*.json 文件传递，避免prompt长度超限
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

# =============================================================================
# 目录定义（新数据目录结构，不再使用 .github/process/）
# =============================================================================

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
PRODUCTS_DIR = DATA_DIR / "products"
PROGRESS_DIR = DATA_DIR / "progress"
STATE_DIR = DATA_DIR / "state"
INPUTS_DIR = DATA_DIR / "inputs"
LOGS_DIR = DATA_DIR / "logs"
SUBPROCESS_LOGS_DIR = LOGS_DIR / "orchestrator_subprocess"
TMP_DIR = DATA_DIR / "tmp"
HEARTBEAT_FILE = DATA_DIR / "heartbeat.txt"

for d in (DATA_DIR, PRODUCTS_DIR, PROGRESS_DIR, STATE_DIR, INPUTS_DIR, LOGS_DIR, SUBPROCESS_LOGS_DIR, TMP_DIR):
    d.mkdir(parents=True, exist_ok=True)

# =============================================================================
# Kimi CLI 路径检测
# =============================================================================

KIMI_CLI: Optional[Path] = None


def _detect_kimi_cli() -> Path:
    """检测 Kimi CLI 可执行文件路径。"""
    global KIMI_CLI
    if KIMI_CLI is not None:
        return KIMI_CLI

    # 1. 尝试从 PATH 中查找
    kimi_from_path = shutil.which("kimi")
    if kimi_from_path:
        KIMI_CLI = Path(kimi_from_path)
        return KIMI_CLI

    # 2. Windows 默认安装路径
    windows_default = Path(
        "C:/Users/MSN/AppData/Roaming/Code/User/globalStorage/"
        "moonshot-ai.kimi-code/bin/kimi/kimi.exe"
    )
    if windows_default.exists():
        KIMI_CLI = windows_default
        return KIMI_CLI

    # 3. 其他常见路径
    alt_paths = [
        Path.home() / ".local" / "bin" / "kimi",
        Path("/usr/local/bin/kimi"),
        Path("/usr/bin/kimi"),
    ]
    for p in alt_paths:
        if p.exists():
            KIMI_CLI = p
            return KIMI_CLI

    raise RuntimeError(
        "Kimi CLI 未找到。请确保已安装 Kimi Code CLI，或将其添加到系统 PATH。\n"
        "安装地址: https://github.com/moonshot-ai/kimi-code"
    )


# =============================================================================
# 安全打印
# =============================================================================

def _safe_print(*args: object) -> None:
    try:
        message = " ".join(str(arg) for arg in args)
        sys.stdout.write(message + "\n")
        sys.stdout.flush()
    except Exception:
        pass


# =============================================================================
# 文件清理：启动时删除过期文件
# =============================================================================

CLEANUP_RULES: Dict[str, int] = {
    "tmp": 1,           # data/tmp/ 保留1天
    "inputs": 1,        # data/inputs/ 保留1天
    "products": 2,      # data/products/ 保留2天
    "progress": 2,      # data/progress/ 保留2天
    "state": 2,         # data/state/ 保留2天
    "logs": 30,         # data/logs/ 保留30天
}


def cleanup_expired_files() -> None:
    """启动时清理过期文件。"""
    now = datetime.now()
    total_removed = 0

    for subdir_name, retain_days in CLEANUP_RULES.items():
        subdir = DATA_DIR / subdir_name
        if not subdir.exists():
            continue

        cutoff = now - timedelta(days=retain_days)
        for item in subdir.rglob("*"):
            if not item.is_file():
                continue
            try:
                mtime = datetime.fromtimestamp(item.stat().st_mtime)
                if mtime < cutoff:
                    item.unlink()
                    total_removed += 1
            except Exception:
                pass

    if total_removed > 0:
        _safe_print(f"🧹 已清理 {total_removed} 个过期文件")


# =============================================================================
# 保活机制：心跳文件
# =============================================================================

class HeartbeatMonitor:
    """每30秒写入心跳文件，防止长时间运行被系统kill。"""

    def __init__(self, interval_seconds: int = 30):
        self.interval = interval_seconds
        self._last_beat = 0.0

    def beat(self, message: str = "") -> None:
        now = time.time()
        if now - self._last_beat < self.interval:
            return
        self._last_beat = now

        try:
            HEARTBEAT_FILE.write_text(
                f"alive\ntimestamp: {datetime.now().isoformat()}\nmessage: {message}\n",
                encoding="utf-8",
            )
        except Exception:
            pass


# =============================================================================
# 状态机：支持断点续行
# =============================================================================

class AnalysisStateMachine:
    """分析流程状态机，支持断点续行。"""

    STATES = ["idle", "macro_done", "sector_done", "stock_done", "review_done", "backtest_done", "report_done"]

    def __init__(self, analysis_date: str):
        self.analysis_date = analysis_date
        self.state_file = STATE_DIR / f"state_{analysis_date}.json"
        self.state = self._load_state()

    def _load_state(self) -> str:
        if self.state_file.exists():
            try:
                data = json.loads(self.state_file.read_text(encoding="utf-8"))
                return data.get("state", "idle")
            except Exception:
                pass

        # 从产物文件推断进度（校验内容有效性）
        date_str = self.analysis_date
        checks = [
            ("macro", "macro_done"),
            ("sector", "sector_done"),
            ("stock", "stock_done"),
            ("review", "review_done"),
        ]
        inferred_state = "idle"
        for agent_type, state in checks:
            product = load_product(agent_type, date_str)
            if product is not None:
                inferred_state = state
            else:
                break
        return inferred_state

    def transition(self, new_state: str) -> None:
        self.state = new_state
        self.state_file.write_text(
            json.dumps(
                {
                    "state": new_state,
                    "timestamp": datetime.now().isoformat(),
                    "analysis_date": self.analysis_date,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def get_next_step(self) -> str:
        idx = self.STATES.index(self.state)
        return "complete" if idx >= len(self.STATES) - 1 else self.STATES[idx + 1]


# =============================================================================
# 进度监控
# =============================================================================

class ProgressMonitor:
    def __init__(self, analysis_date: str):
        self.analysis_date = analysis_date
        self.json_file = PROGRESS_DIR / f"progress_{analysis_date}.json"
        self.md_file = PROGRESS_DIR / f"progress_{analysis_date}.md"
        self.start_time = datetime.now()
        self.completed: List[str] = []
        self.current_stage = ""
        self.current_target = ""

    def update(self, stage: str, target: str = "") -> None:
        self.current_stage = stage
        self.current_target = target
        elapsed = (datetime.now() - self.start_time).total_seconds()

        payload = {
            "analysis_date": self.analysis_date,
            "current_stage": stage,
            "current_target": target,
            "completed_stages": self.completed,
            "start_time": self.start_time.isoformat(),
            "elapsed_seconds": int(elapsed),
            "last_update": datetime.now().isoformat(),
        }
        self.json_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        lines = [
            f"# 分析进度：{self.analysis_date}",
            "",
            f"- 当前阶段：{stage}",
            f"- 当前目标：{target or 'N/A'}",
            f"- 已耗时：{elapsed / 60:.1f} 分钟",
            f"- 已完成：{', '.join(self.completed) if self.completed else '无'}",
            f"- 最后更新：{datetime.now().strftime('%H:%M:%S')}",
        ]
        self.md_file.write_text("\n".join(lines), encoding="utf-8")

    def mark_complete(self, stage: str) -> None:
        if stage not in self.completed:
            self.completed.append(stage)
        self.update(stage=stage)


# =============================================================================
# 产物文件轮询
# =============================================================================

def wait_for_product(agent_type: str, analysis_date: str, timeout: int = 2700, heartbeat: Optional[HeartbeatMonitor] = None, max_retries: int = 2) -> Optional[Path]:
    """轮询等待Agent产物文件生成。产物就绪后执行Schema校验。

    若产物校验失败：
    1. 保留错误产物文件（让Agent能看到自己的产物）
    2. 将详细校验错误写入 feedback 文件，供Agent读取并针对性修复
    3. 若Agent进程仍在运行，继续等待其读取feedback并修复
    4. 若Agent进程已退出且未达最大重试次数，重新启动Agent并传入feedback
    5. 仅当重试耗尽或超时时才返回None
    """
    from agent_runtime.schemas import validate_product

    product_file = PRODUCTS_DIR / f"{agent_type}_{analysis_date}.json"
    feedback_file = INPUTS_DIR / f"validation_feedback_{agent_type}_{analysis_date}.json"
    start = time.time()
    retry_count = 0

    _safe_print(f"  ⏳ 等待产物: {product_file.name} (超时 {timeout}s, 最大重试 {max_retries} 次)")

    while time.time() - start < timeout:
        # 检查Agent进程是否已崩溃
        proc = _agent_processes.get(agent_type)
        proc_exited = proc is not None and proc.poll() is not None

        if proc_exited:
            returncode = proc.returncode
            del _agent_processes[agent_type]
            log_file = _agent_log_files.pop(agent_type, None)
            _safe_print(f"  ❌ Agent进程已退出（退出码: {returncode}）")
            if log_file:
                _safe_print(f"  📝 子进程日志: {log_file}")

            # 进程退出但产物可能已存在，先检查产物
            if not product_file.exists():
                return None

        # 进程健康检查：日志文件超过N分钟未更新，可能hang住
        if not proc_exited:
            log_file = _agent_log_files.get(agent_type)
            if log_file and log_file.exists():
                log_mtime = log_file.stat().st_mtime
                log_stale_minutes = (time.time() - log_mtime) / 60
                if log_stale_minutes > 30:
                    _safe_print(f"  ⚠️ Agent日志 {log_stale_minutes:.0f} 分钟未更新，判定为hang住，强制终止")
                    proc = _agent_processes.get(agent_type)
                    if proc is not None:
                        try:
                            proc.kill()
                            proc.wait(timeout=5)
                        except Exception:
                            pass
                        del _agent_processes[agent_type]
                        _agent_log_files.pop(agent_type, None)
                    # 清除可能不完整的产物，避免下次读到错误产物
                    if product_file.exists():
                        try:
                            product_file.unlink()
                        except Exception:
                            pass
                    return None
                elif log_stale_minutes > 20:
                    _safe_print(f"  ⚠️ Agent日志 {log_stale_minutes:.0f} 分钟未更新，可能hang住")

        if product_file.exists():
            time.sleep(2)
            try:
                data = json.loads(product_file.read_text(encoding="utf-8"))
                errors = validate_product(data, agent_type)
                if errors:
                    _safe_print(f"  ⚠️ 产物校验失败: {product_file.name}")
                    for err in errors:
                        _safe_print(f"    - {err}")

                    if retry_count < max_retries:
                        retry_count += 1
                        # 分类错误：Schema错误 vs 内容质量错误
                        schema_errors = [e for e in errors if e.startswith("[Schema]") or "必填字段" in e or "产物" in e]
                        content_errors = [e for e in errors if e.startswith("[内容]")]
                        other_errors = [e for e in errors if e not in schema_errors and e not in content_errors]

                        # 写入feedback文件，让Agent知道具体哪里不合格
                        # 同时附带当前产物内容，避免新进程丢失上下文
                        feedback = {
                            "agent_type": agent_type,
                            "analysis_date": analysis_date,
                            "retry_count": retry_count,
                            "max_retries": max_retries,
                            "validation_errors": errors,
                            "categorized": {
                                "schema_errors": schema_errors,
                                "content_quality_errors": content_errors,
                                "other_errors": other_errors,
                            },
                            "product_path": str(product_file),
                            "previous_product": data,
                            "instruction": (
                                "你的产物双层校验未通过。\n"
                                "- [Schema错误] = JSON结构/必填字段缺失，必须修复格式。\n"
                                "- [内容错误] = 分析深度/输出格式不符合Prompt要求（如缺少五维评分、A/B分桶、Stage2审计等），必须补充内容。\n"
                                "请根据上述错误列表修复产物后重新写入。\n"
                                "previous_product 字段包含了你之前生成的产物内容，请在此基础上修改，不要从头开始。"
                            ),
                        }
                        try:
                            feedback_file.write_text(json.dumps(feedback, ensure_ascii=False, indent=2), encoding="utf-8")
                            _safe_print(f"  📝 已写入校验反馈: {feedback_file.name}")
                        except Exception as exc:
                            _safe_print(f"  ⚠️ 写入feedback失败: {exc}")

                        # 终止当前Agent进程并重新启动，确保新进程能读取feedback并修复
                        _safe_print(f"  🔄 准备第 {retry_count}/{max_retries} 次重试")
                        if not proc_exited and proc is not None:
                            try:
                                proc.terminate()
                                proc.wait(timeout=10)
                            except Exception:
                                try:
                                    proc.kill()
                                except Exception:
                                    pass
                            _agent_processes.pop(agent_type, None)
                        # 删除旧产物，避免立即再次读到错误产物
                        try:
                            product_file.unlink(missing_ok=True)
                            _safe_print(f"  🗑️ 已清除旧产物，等待Agent重新生成")
                        except Exception:
                            pass
                        try:
                            ctx = _get_agent_context(agent_type, analysis_date)
                            ctx["validation_feedback"] = feedback
                            run_agent(agent_type, analysis_date, ctx)
                            continue
                        except Exception as exc:
                            _safe_print(f"  ❌ 重新启动Agent失败: {exc}")
                            return None
                    else:
                        _safe_print(f"  ❌ 重试次数耗尽 ({max_retries} 次)，放弃等待")
                        # 清理feedback文件
                        try:
                            feedback_file.unlink(missing_ok=True)
                        except Exception:
                            pass
                        return None

                # 校验通过，清理feedback文件
                try:
                    feedback_file.unlink(missing_ok=True)
                except Exception:
                    pass
                _safe_print(f"  ✅ 产物就绪且校验通过: {product_file.name}")
                _inject_downstream_contract(agent_type, analysis_date)
                return product_file
            except Exception:
                pass

        time.sleep(10)
        if heartbeat:
            heartbeat.beat(f"等待 {agent_type} 产物中...")

    # 超时清理
    if agent_type in _agent_processes:
        del _agent_processes[agent_type]
    try:
        feedback_file.unlink(missing_ok=True)
    except Exception:
        pass
    _safe_print(f"  ❌ 等待超时: {product_file.name}")
    return None


# =============================================================================
# 产物标准化读写
# =============================================================================

def write_product(agent_type: str, analysis_date: str, data: Dict[str, Any], downstream_contract: Optional[Dict[str, Any]] = None) -> Path:
    agent_name_map = {
        "macro": "macro_analyst",
        "sector": "sector_scout",
        "stock": "stock_picker",
        "review": "stock_reviewer",
    }
    stage_map = {
        "macro": "macro",
        "sector": "sector",
        "stock": "picker",
        "review": "reviewer",
    }
    product_file = PRODUCTS_DIR / f"{agent_type}_{analysis_date}.json"
    payload: Dict[str, Any] = {
        "analysis_date": analysis_date,
        "agent": agent_name_map.get(agent_type, agent_type),
        "stage": stage_map.get(agent_type, agent_type),
        "execution_time_seconds": 0,
        "data_gaps": [],
        **data,
    }
    if downstream_contract:
        payload["downstream_contract"] = downstream_contract
    _atomic_write(product_file, json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return product_file


def _inject_downstream_contract(agent_type: str, analysis_date: str) -> None:
    """从 agent_input 读取 downstream_contract 注入产物（如产物中缺失）。"""
    input_file = INPUTS_DIR / f"agent_input_{agent_type}_{analysis_date}.json"
    product_file = PRODUCTS_DIR / f"{agent_type}_{analysis_date}.json"
    if not input_file.exists() or not product_file.exists():
        return
    try:
        input_data = json.loads(input_file.read_text(encoding="utf-8"))
        contract = input_data.get("downstream_contract")
        if not contract:
            return
        product_data = json.loads(product_file.read_text(encoding="utf-8"))
        if "downstream_contract" not in product_data:
            product_data["downstream_contract"] = contract
            _atomic_write(
                product_file,
                json.dumps(product_data, ensure_ascii=False, indent=2, default=str),
            )
            _safe_print(f"  📝 已注入 downstream_contract 到产物: {product_file.name}")
    except Exception:
        pass


def load_product(agent_type: str, analysis_date: str) -> Optional[Dict[str, Any]]:
    product_file = PRODUCTS_DIR / f"{agent_type}_{analysis_date}.json"
    if not product_file.exists():
        return None
    try:
        return json.loads(product_file.read_text(encoding="utf-8"))
    except Exception as exc:
        _safe_print(f"  ⚠️ 产物解析失败 {product_file.name}: {exc}")
        return None


_FEEDBACK_ADJUSTMENTS_PATH = Path("backtest/results/daily_feedback/feedback_adjustments.json")


def _load_feedback_adjustments() -> Dict[str, Any]:
    """读取累积的回测修正建议。文件不存在时返回空字典。"""
    if not _FEEDBACK_ADJUSTMENTS_PATH.exists():
        return {}
    try:
        return json.loads(_FEEDBACK_ADJUSTMENTS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _get_agent_relevant_adjustments(agent_type: str, all_adjustments: Dict[str, Any]) -> Dict[str, Any]:
    """从累积修正建议中筛选与当前Agent相关的内容。"""
    relevant: Dict[str, Any] = {}
    adjustments = all_adjustments.get("adjustments", {})
    if not adjustments:
        return relevant

    # 映射：agent_type -> 相关的adjustment key前缀或模块名
    agent_keywords = {
        "macro": ["bias", "emotion", "position", "macro"],
        "sector": ["sector", "launch_day", "momentum", "volume"],
        "stock": ["stock_picker", "stop_loss", "momentum_filter", "track"],
        "review": ["review", "stage1", "stage2", "risk"],
        "backtest": ["backtest", "hit_rate", "sample"],
    }
    keywords = agent_keywords.get(agent_type, [agent_type])

    for key, value in adjustments.items():
        if key == "notes":
            relevant["notes"] = value
            continue
        for kw in keywords:
            if kw.lower() in key.lower():
                relevant[key] = value
                break
    return relevant


# =============================================================================
# Fallback 数据
# =============================================================================

def get_macro_fallback(analysis_date: str) -> Dict[str, Any]:
    return {
        "agent": "macro_analyst",
        "stage": "macro",
        "analysis_date": analysis_date,
        "from_fallback": True,
        "output": {
            "rating": "中性偏空",
            "position_coefficient": 0.3,
            "emotion_stage": "冰点",
            "bull_prob": "20%~30%",
            "neutral_prob": "40%~50%",
            "bear_prob": "25%~35%",
            "key_drivers": ["宏观数据获取失败，使用保守fallback"],
            "key_risks": ["数据缺失，结论可靠性低"],
        },
        "data_sources": {},
        "data_gaps": [{"field": "all_macro", "reason": "Agent执行失败或超时", "impact": "使用fallback仓位0.3，结论可靠性低"}],
    }


def get_sector_fallback(analysis_date: str) -> Dict[str, Any]:
    return {
        "agent": "sector_scout",
        "stage": "sector",
        "analysis_date": analysis_date,
        "from_fallback": True,
        "macro_input": {"rating": "中性偏空", "position_coefficient": 0.3},
        "sectors": [],
        "excluded": [],
        "data_gaps": [{"field": "all_sectors", "reason": "Agent执行失败或超时", "impact": "无推荐板块"}],
    }


def get_stock_fallback(analysis_date: str) -> Dict[str, Any]:
    return {
        "agent": "stock_picker",
        "stage": "picker",
        "analysis_date": analysis_date,
        "from_fallback": True,
        "stocks": [],
        "excluded": [],
        "data_gaps": [{"field": "all_stocks", "reason": "Agent执行失败或超时", "impact": "无推荐个股"}],
    }


def get_review_fallback(analysis_date: str) -> Dict[str, Any]:
    return {
        "agent": "stock_reviewer",
        "stage": "reviewer",
        "analysis_date": analysis_date,
        "from_fallback": True,
        "decisions": [],
        "eliminated": [],
        "data_gaps": [{"field": "all_reviews", "reason": "Agent执行失败或超时", "impact": "无审核结论"}],
    }


# =============================================================================
# 错误记录
# =============================================================================

def log_agent_error(agent_type: str, analysis_date: str, error: Exception) -> None:
    """记录Agent错误到 error_registry。"""
    try:
        from agent_runtime.analysis_logging import record_error_event
        record_error_event(
            service=f"orchestrator_{agent_type}",
            stage="agent_execution",
            error=error,
            analysis_date=analysis_date,
            error_key=f"orchestrator.{agent_type}_failed",
            impact=f"{agent_type} Agent执行失败",
            workflow_fix="检查Agent日志和产物文件",
        )
    except Exception:
        pass


# =============================================================================
# 更新 current.md（已废弃，改用 ProcessContext.update_current）
# =============================================================================

def update_current_md(analysis_date: str, status: str, detail: str = "") -> None:
    """【已废弃】分析完成后更新 current.md 索引。

    新代码应直接使用 ProcessContext.update_current()。
    本函数保留用于兼容旧调用点。
    """
    from agent_runtime.analysis_logging import ProcessContext
    try:
        ctx = ProcessContext(analysis_date=analysis_date, task_name="daily_commander")
        ctx.update_current(
            title=f"Pipeline {status}",
            summary_lines=[detail, f"状态: {status}"],
        )
    except Exception as exc:
        _safe_print(f"  ⚠️ 更新 current.md 失败: {exc}")


# =============================================================================
# 启动独立Agent（强制模式B）
# =============================================================================

def _get_agent_context(agent_type: str, analysis_date: str) -> Dict[str, Any]:
    """重试时重建Agent上下文。优先读取之前写入的input文件，否则构建最小上下文。"""
    input_file = INPUTS_DIR / f"agent_input_{agent_type}_{analysis_date}.json"
    if input_file.exists():
        try:
            return json.loads(input_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    # 最小化上下文兜底
    return {
        "analysis_date": analysis_date,
        "task": agent_type,
        "output_file": str(PRODUCTS_DIR / f"{agent_type}_{analysis_date}.json"),
    }


def _write_agent_input(agent_type: str, analysis_date: str, context: Dict[str, Any]) -> Path:
    """将Agent上下文写入文件，避免prompt过长。"""
    input_file = INPUTS_DIR / f"agent_input_{agent_type}_{analysis_date}.json"
    input_file.write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")
    return input_file


# 全局进程跟踪表：agent_type -> subprocess.Popen
_agent_processes: Dict[str, subprocess.Popen] = {}

# 全局子进程日志文件跟踪表：agent_type -> Path
_agent_log_files: Dict[str, Path] = {}


def _atomic_write(path: Path, content: str) -> None:
    """原子写入：先写临时文件，再重命名，避免读取到不完整内容。"""
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(path)


def _stream_to_log(pipe, log_path: Path, lock: threading.Lock) -> None:
    """后台线程：将子进程输出流持续写入日志文件。"""
    try:
        with open(log_path, "ab") as f:
            for line in iter(pipe.readline, b""):
                f.write(line)
                f.flush()
    except Exception:
        pass
    finally:
        pipe.close()


def _build_subagent_config() -> Path:
    """创建子进程专用配置文件：继承主配置，但禁用 plan mode。"""
    main_config = ROOT_DIR / ".kimi" / "config.toml"
    subagent_config = DATA_DIR / "tmp" / "config_subagent.toml"
    subagent_config.parent.mkdir(parents=True, exist_ok=True)

    if main_config.exists():
        content = main_config.read_text(encoding="utf-8")
        # 禁用 plan mode，防止子进程卡住等待用户批准
        content = content.replace("default_plan_mode = true", "default_plan_mode = false")
    else:
        # 兜底：主配置不存在时写最小配置
        content = (
            'default_model = "kimi-code/kimi-for-coding"\n'
            "default_thinking = true\n"
            "default_yolo = true\n"
            "default_plan_mode = false\n"
        )
    subagent_config.write_text(content, encoding="utf-8")
    return subagent_config


def run_agent(agent_type: str, analysis_date: str, context: Dict[str, Any]) -> None:
    """强制模式B：通过Kimi CLI启动独立Agent进程。

    此函数启动进程并保存进程对象到全局跟踪表。调用方需使用 wait_for_product() 轮询产物。
    启动后若进程在3秒内退出，立即抛出异常，避免空等45分钟。
    """
    kimi = _detect_kimi_cli()
    agent_yaml_map = {
        "macro": "stock-macro-analyst.yaml",
        "sector": "stock-sector-scout.yaml",
        "stock": "stock-picker.yaml",
        "review": "stock-reviewer.yaml",
        "backtest": "backtest-feedback.yaml",
    }
    yaml_file = ROOT_DIR / ".kimi" / "agents" / agent_yaml_map.get(agent_type, f"stock-{agent_type.replace('_', '-')}.yaml")

    if not yaml_file.exists():
        raise FileNotFoundError(f"Agent YAML 不存在: {yaml_file}")

    # 注入回测修正建议（闭环反馈）
    feedback_adj = _load_feedback_adjustments()
    agent_adj = _get_agent_relevant_adjustments(agent_type, feedback_adj)
    if agent_adj:
        context["backtest_adjustments"] = agent_adj
        _safe_print(f"  🔄 已注入 {len(agent_adj)} 条回测修正建议")

    # 写入上下文文件
    input_file = _write_agent_input(agent_type, analysis_date, context)

    # 构建精简prompt（只传文件路径）
    prompt = (
        f"分析日期: {analysis_date}; "
        f"任务: {agent_type}; "
        f"输入文件: {input_file}; "
        f"产物文件: {PRODUCTS_DIR}/{agent_type}_{analysis_date}.json; "
        f"请先读取输入文件获取完整指令。"
    )

    # 使用子进程专用配置（禁用 plan mode，防止独立进程卡住）
    subagent_config = _build_subagent_config()

    cmd = [
        str(kimi), "--print", "--yolo",
        "--config-file", str(subagent_config),
        "--agent-file", str(yaml_file),
        "--prompt", prompt,
    ]

    _safe_print(f"  🚀 启动Agent: {agent_type} (Kimi CLI)")

    # 创建子进程独立日志文件
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    log_file = SUBPROCESS_LOGS_DIR / f"{agent_type}_{timestamp}.log"
    SUBPROCESS_LOGS_DIR.mkdir(parents=True, exist_ok=True)

    # 启动独立进程，捕获 stdout/stderr
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    _agent_processes[agent_type] = proc
    _agent_log_files[agent_type] = log_file

    # 启动后台线程持续 Drain PIPE，防止阻塞子进程
    lock = threading.Lock()
    threading.Thread(target=_stream_to_log, args=(proc.stdout, log_file, lock), daemon=True).start()
    threading.Thread(target=_stream_to_log, args=(proc.stderr, log_file, lock), daemon=True).start()

    # 启动后短暂等待，检测是否立即崩溃
    time.sleep(3)
    if proc.poll() is not None:
        returncode = proc.returncode
        del _agent_processes[agent_type]
        _safe_print(f"  ❌ Agent进程启动后立即退出（退出码: {returncode}）")
        _safe_print(f"  📝 子进程日志: {log_file}")
        raise RuntimeError(f"{agent_type} 进程启动失败，退出码: {returncode}，日志: {log_file}")


# =============================================================================
# 上游产物前置检查 + 产物契约验证
# =============================================================================

def _get_nested_field(data: Dict[str, Any], field_path: str) -> Any:
    """按点号路径从嵌套字典取值，如 'output.rating'。不存在时返回 None。"""
    parts = field_path.split(".")
    value: Any = data
    for part in parts:
        if isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return None
    return value


def _validate_contract(product: Dict[str, Any], contract_fields: List[str]) -> List[str]:
    """验证产物是否包含契约要求的所有字段。返回错误列表（空表示通过）。"""
    errors: List[str] = []
    for field_path in contract_fields:
        if _get_nested_field(product, field_path) is None:
            errors.append(f"缺少契约字段: {field_path}")
    return errors


def require_upstream_product(agent_type: str, analysis_date: str, contracts: Optional[Dict[str, List[str]]] = None) -> Dict[str, Any]:
    """进入某 stage 前强制检查上游产物是否存在、内容非空、且满足契约字段要求。

    返回产物 dict，上游缺失或契约不满足时抛出 RuntimeError 阻断执行。
    """
    upstream_map = {
        "sector": ["macro"],
        "stock": ["macro", "sector"],
        "review": ["stock"],
        "backtest": ["macro", "sector", "stock", "review"],
        "report": ["macro", "sector", "stock", "review", "backtest"],
    }
    # 注：backtest 依赖的是历史 daily_analysis 快照（非当日产物），由 run_backtest_stage 自行检查
    required = upstream_map.get(agent_type, [])
    missing = []
    results: Dict[str, Any] = {}
    for upstream in required:
        path = PRODUCTS_DIR / f"{upstream}_{analysis_date}.json"
        if not path.exists():
            missing.append(f"{upstream}_{analysis_date}.json (不存在)")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            missing.append(f"{upstream}_{analysis_date}.json (解析失败: {exc})")
            continue
        # 内容非空检查
        content_key = {"macro": "output", "sector": "sectors", "stock": "stocks", "review": "decisions"}.get(upstream)
        if content_key and not data.get(content_key):
            missing.append(f"{upstream}_{analysis_date}.json (内容为空)")
            continue
        # 产物契约字段检查
        if contracts and upstream in contracts:
            contract_errors = _validate_contract(data, contracts[upstream])
            if contract_errors:
                for err in contract_errors:
                    missing.append(f"{upstream}_{analysis_date}.json ({err})")
                continue
        results[upstream] = data
    if missing:
        raise RuntimeError(
            f"[{agent_type}] 上游产物检查失败，必须先完成上游阶段。\n"
            f"缺失: {missing}\n"
            f"严禁跳过阶段！必须按序: macro → sector → stock → review → backtest → report"
        )
    return results


# =============================================================================
# 各阶段执行函数（强制模式B）
# =============================================================================

def run_macro_stage(analysis_date: str, progress: ProgressMonitor, heartbeat: HeartbeatMonitor) -> bool:
    _safe_print("\n" + "=" * 60)
    _safe_print(f"📊 Step 1/6: 宏观分析师 ({analysis_date})")
    _safe_print("=" * 60)
    progress.update("macro", "宏观环境分析")

    try:
        context = {
            "analysis_date": analysis_date,
            "agent_type": "macro_analyst",
            "task": "macro_analysis",
            "output_file": str(PRODUCTS_DIR / f"macro_{analysis_date}.json"),
            "instructions": "分析A股宏观环境，输出宏观评级、仓位系数、牛熊概率、情绪阶段。",
            "required_reads": [
                {
                    "path": ".kimi/skills/workflow-discipline/FIVE_STAGE_TEMPLATE.md",
                    "reason": "五阶段工作流通用规范"
                },
                {
                    "path": ".kimi/skills/workflow-discipline/AGENT_COMMON_TEMPLATE.md",
                    "reason": "Agent通用执行规范"
                },
                {
                    "path": "data/summary/repeated-error-playbook.md",
                    "reason": "历史上本Agent曾犯过的错误"
                },
            ],
            "downstream_contract": {
                "required_fields": ["output.rating", "output.position_coefficient", "output.emotion_stage"],
                "optional_fields": ["output.index_forecasts", "output.five_dimensions"],
                "downstream_agent": "sector_scout",
            },
            "scripts": {
                "verify": "python -m agent_runtime.scripts.verify_cli",
                "save_verified": "python -m agent_runtime.scripts.save_verified_cli",
            },
            "data_sources": ["ai_inference", "browser_verified", "search_verified"],
            "rate_limit_seconds": 2,
        }
        run_agent("macro", analysis_date, context)
        product = wait_for_product("macro", analysis_date, heartbeat=heartbeat)
        if product is None:
            raise TimeoutError("宏观Agent超时")
        _safe_print("  ✅ 宏观分析完成")
        progress.mark_complete("macro")
        return True
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as exc:
        _safe_print(f"  ❌ 宏观分析失败: {exc}")
        log_agent_error("macro", analysis_date, exc)
        write_product("macro", analysis_date, get_macro_fallback(analysis_date))
        progress.mark_complete("macro")
        return True
    except Exception as exc:
        _safe_print(f"  ❌ 宏观分析失败 (未预期错误): {exc}")
        log_agent_error("macro", analysis_date, exc)
        write_product("macro", analysis_date, get_macro_fallback(analysis_date))
        progress.mark_complete("macro")
        return True


def run_sector_stage(analysis_date: str, progress: ProgressMonitor, heartbeat: HeartbeatMonitor) -> bool:
    _safe_print("\n" + "=" * 60)
    _safe_print(f"📈 Step 2/6: 板块侦察员 ({analysis_date})")
    _safe_print("=" * 60)
    progress.update("sector", "板块行情发现")

    # 前置检查：上游宏观产物必须存在且内容非空
    try:
        upstream = require_upstream_product("sector", analysis_date, contracts={"macro": ["output.rating", "output.position_coefficient"]})
        macro_product = upstream["macro"]
        macro_rating = macro_product.get("output", {}).get("rating", "中性")
        _safe_print(f"  📋 宏观输入: {macro_rating} (仓位系数 {macro_product.get('output', {}).get('position_coefficient', 0.5)})")
    except RuntimeError as exc:
        _safe_print(f"  ❌ {exc}")
        write_product("sector", analysis_date, get_sector_fallback(analysis_date))
        progress.mark_complete("sector")
        return True

    try:
        context = {
            "analysis_date": analysis_date,
            "agent_type": "sector_scout",
            "task": "sector_scan",
            "output_file": str(PRODUCTS_DIR / f"sector_{analysis_date}.json"),
            "macro_rating": macro_rating,
            "instructions": "扫描A股强势板块，五维评分过滤接盘风险。",
            "required_reads": [
                {"path": ".kimi/skills/workflow-discipline/FIVE_STAGE_TEMPLATE.md", "reason": "五阶段工作流通用规范"},
                {"path": ".kimi/skills/workflow-discipline/AGENT_COMMON_TEMPLATE.md", "reason": "Agent通用执行规范"},
                {"path": "data/summary/repeated-error-playbook.md", "reason": "历史上本Agent曾犯过的错误"},
            ],
            "upstream_products": [
                {"agent": "macro_analyst", "path": str(PRODUCTS_DIR / f"macro_{analysis_date}.json"), "contract": ["output.rating", "output.position_coefficient"]},
            ],
            "downstream_contract": {
                "required_fields": ["sectors", "macro_input"],
                "downstream_agent": "stock_picker",
            },
            "scripts": {
                "verify": "python -m agent_runtime.scripts.verify_cli",
                "save_verified": "python -m agent_runtime.scripts.save_verified_cli",
            },
            "data_sources": ["ai_inference", "browser_verified", "search_verified"],
            "rate_limit_seconds": 2,
        }
        run_agent("sector", analysis_date, context)
        product = wait_for_product("sector", analysis_date, heartbeat=heartbeat)
        if product is None:
            raise TimeoutError("板块Agent超时")
        _safe_print("  ✅ 板块侦察完成")
        progress.mark_complete("sector")
        return True
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as exc:
        _safe_print(f"  ❌ 板块侦察失败: {exc}")
        log_agent_error("sector", analysis_date, exc)
        write_product("sector", analysis_date, get_sector_fallback(analysis_date))
        progress.mark_complete("sector")
        return True
    except Exception as exc:
        _safe_print(f"  ❌ 板块侦察失败 (未预期错误): {exc}")
        log_agent_error("sector", analysis_date, exc)
        write_product("sector", analysis_date, get_sector_fallback(analysis_date))
        progress.mark_complete("sector")
        return True


def run_stock_stage(analysis_date: str, progress: ProgressMonitor, heartbeat: HeartbeatMonitor) -> bool:
    _safe_print("\n" + "=" * 60)
    _safe_print(f"🎯 Step 3/6: 个股筛选员 ({analysis_date})")
    _safe_print("=" * 60)
    progress.update("stock", "个股筛选")

    # 前置检查：上游宏观+板块产物必须存在且内容非空
    try:
        upstream = require_upstream_product("stock", analysis_date, contracts={"macro": ["output.rating"], "sector": ["sectors"]})
        macro_product = upstream["macro"]
        sector_product = upstream["sector"]
        macro_rating = macro_product.get("output", {}).get("rating", "中性")
        sectors = [s.get("sector", "") for s in sector_product.get("sectors", [])]
        if not sectors:
            _safe_print("  ⚠️ 无候选板块，跳过个股筛选")
            write_product("stock", analysis_date, get_stock_fallback(analysis_date))
            progress.mark_complete("stock")
            return True
    except RuntimeError as exc:
        _safe_print(f"  ❌ {exc}")
        write_product("stock", analysis_date, get_stock_fallback(analysis_date))
        progress.mark_complete("stock")
        return True

    _safe_print(f"  📋 候选板块: {sectors}")

    # 读取上次 reviewer 反馈（反向传播）
    picker_feedback = _load_picker_feedback()
    feedback_note = ""
    if picker_feedback and picker_feedback.get("suggestion") == "relax_thresholds":
        feedback_note = (
            f"【反向传播反馈】上次分析({picker_feedback.get('last_analysis_date')}) "
            f"淘汰率高达 {picker_feedback.get('elimination_rate', 0):.0%} "
            f"({picker_feedback.get('eliminated_count')}/{picker_feedback.get('total_candidates')})。"
            f"本次建议适当放宽技术面评分阈值（如 A_TRACK_TECH_MIN 和 B_TRACK_TECH_MIN 下调 3-5 分），"
            f"避免过度淘汰。"
        )
        _safe_print(f"  🔄 {feedback_note}")

    try:
        context = {
            "analysis_date": analysis_date,
            "agent_type": "stock_picker",
            "task": "stock_picking",
            "output_file": str(PRODUCTS_DIR / f"stock_{analysis_date}.json"),
            "sectors": sectors,
            "macro_rating": macro_rating,
            "instructions": "A/B轨分桶，技术面+基本面+估值锚测算。" + (" " + feedback_note if feedback_note else ""),
            "required_reads": [
                {"path": ".kimi/skills/workflow-discipline/FIVE_STAGE_TEMPLATE.md", "reason": "五阶段工作流通用规范"},
                {"path": ".kimi/skills/workflow-discipline/AGENT_COMMON_TEMPLATE.md", "reason": "Agent通用执行规范"},
                {"path": "data/summary/repeated-error-playbook.md", "reason": "历史上本Agent曾犯过的错误"},
            ],
            "upstream_products": [
                {"agent": "macro_analyst", "path": str(PRODUCTS_DIR / f"macro_{analysis_date}.json"), "contract": ["output.rating"]},
                {"agent": "sector_scout", "path": str(PRODUCTS_DIR / f"sector_{analysis_date}.json"), "contract": ["sectors"]},
            ],
            "downstream_contract": {
                "required_fields": ["stocks", "excluded"],
                "downstream_agent": "stock_reviewer",
            },
            "scripts": {
                "verify": "python -m agent_runtime.scripts.verify_cli",
                "save_verified": "python -m agent_runtime.scripts.save_verified_cli",
            },
            "data_sources": ["ai_inference", "browser_verified", "search_verified"],
            "rate_limit_seconds": 2,
        }
        run_agent("stock", analysis_date, context)
        product = wait_for_product("stock", analysis_date, heartbeat=heartbeat)
        if product is None:
            raise TimeoutError("个股Agent超时")
        _safe_print("  ✅ 个股筛选完成")
        progress.mark_complete("stock")
        return True
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as exc:
        _safe_print(f"  ❌ 个股筛选失败: {exc}")
        log_agent_error("stock", analysis_date, exc)
        write_product("stock", analysis_date, get_stock_fallback(analysis_date))
        progress.mark_complete("stock")
        return True
    except Exception as exc:
        _safe_print(f"  ❌ 个股筛选失败 (未预期错误): {exc}")
        log_agent_error("stock", analysis_date, exc)
        write_product("stock", analysis_date, get_stock_fallback(analysis_date))
        progress.mark_complete("stock")
        return True


def run_review_stage(analysis_date: str, progress: ProgressMonitor, heartbeat: HeartbeatMonitor) -> bool:
    _safe_print("\n" + "=" * 60)
    _safe_print(f"🔍 Step 4/6: 审核专家 ({analysis_date})")
    _safe_print("=" * 60)
    progress.update("review", "风险审核")

    # 前置检查：上游个股产物必须存在且内容非空
    try:
        upstream = require_upstream_product("review", analysis_date, contracts={"stock": ["stocks"]})
        stock_product = upstream["stock"]
        stocks = stock_product.get("stocks", [])
        if not stocks:
            _safe_print("  ⚠️ 无候选个股，跳过审核")
            write_product("review", analysis_date, get_review_fallback(analysis_date))
            progress.mark_complete("review")
            return True
    except RuntimeError as exc:
        _safe_print(f"  ❌ {exc}")
        write_product("review", analysis_date, get_review_fallback(analysis_date))
        progress.mark_complete("review")
        return True

    _safe_print(f"  📋 候选个股数: {len(stocks)}")

    try:
        context = {
            "analysis_date": analysis_date,
            "agent_type": "stock_reviewer",
            "task": "stock_review",
            "output_file": str(PRODUCTS_DIR / f"review_{analysis_date}.json"),
            "stocks": stocks,
            "instructions": "Stage1硬性淘汰+Stage2 V4.0逻辑审计，输出通过/降级/淘汰。",
            "required_reads": [
                {"path": ".kimi/skills/workflow-discipline/FIVE_STAGE_TEMPLATE.md", "reason": "五阶段工作流通用规范"},
                {"path": ".kimi/skills/workflow-discipline/AGENT_COMMON_TEMPLATE.md", "reason": "Agent通用执行规范"},
                {"path": "data/summary/repeated-error-playbook.md", "reason": "历史上本Agent曾犯过的错误"},
            ],
            "upstream_products": [
                {"agent": "stock_picker", "path": str(PRODUCTS_DIR / f"stock_{analysis_date}.json"), "contract": ["stocks", "excluded"]},
            ],
            "downstream_contract": {
                "required_fields": ["decisions", "eliminated"],
                "downstream_agent": "report",
            },
            "scripts": {
                "verify": "python -m agent_runtime.scripts.verify_cli",
                "save_verified": "python -m agent_runtime.scripts.save_verified_cli",
            },
            "data_sources": ["ai_inference", "browser_verified", "search_verified"],
            "rate_limit_seconds": 2,
        }
        run_agent("review", analysis_date, context)
        product = wait_for_product("review", analysis_date, heartbeat=heartbeat)
        if product is None:
            raise TimeoutError("审核Agent超时")
        _safe_print("  ✅ 审核完成")
        # 反向传播：计算淘汰率并写入反馈文件
        # product 是 Path 对象，需先读取为 dict
        review_data: Dict[str, Any] = {}
        try:
            review_data = json.loads(product.read_text(encoding="utf-8"))
        except Exception as exc:
            _safe_print(f"  ⚠️ 读取审核产物失败: {exc}")
        _write_picker_feedback(analysis_date, review_data)
        feedback = _load_picker_feedback()
        if feedback and feedback.get("elimination_rate", 0) > 0.8:
            _safe_print(f"  ⚠️ 上次淘汰率 {feedback['elimination_rate']:.0%}，建议放宽 picker 阈值")
        progress.mark_complete("review")
        return True
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as exc:
        _safe_print(f"  ❌ 审核失败: {exc}")
        log_agent_error("review", analysis_date, exc)
        write_product("review", analysis_date, get_review_fallback(analysis_date))
        progress.mark_complete("review")
        return True
    except Exception as exc:
        _safe_print(f"  ❌ 审核失败 (未预期错误): {exc}")
        log_agent_error("review", analysis_date, exc)
        write_product("review", analysis_date, get_review_fallback(analysis_date))
        progress.mark_complete("review")
        return True


def _parse_prob(prob_str: str) -> float:
    """将概率字符串如 '30%~40%' 解析为中间值 float。"""
    try:
        nums = [float(n.strip().rstrip("%")) for n in str(prob_str).split("~") if n.strip()]
        if len(nums) == 2:
            return round(sum(nums) / 2 / 100, 2)
        elif nums:
            return round(nums[0] / 100, 2)
    except Exception:
        pass
    return 0.3


def build_snapshot_from_products(analysis_date: str) -> tuple[Optional[Dict[str, Any]], List[str]]:
    """优先从Agent产物文件构建日报快照。产物缺失时返回 (None, 缺失文件名列表)。"""
    required_files = {
        "macro": PRODUCTS_DIR / f"macro_{analysis_date}.json",
        "sector": PRODUCTS_DIR / f"sector_{analysis_date}.json",
        "stock": PRODUCTS_DIR / f"stock_{analysis_date}.json",
        "review": PRODUCTS_DIR / f"review_{analysis_date}.json",
    }
    missing = [name for name, path in required_files.items() if not path.exists()]
    if missing:
        return None, missing

    try:
        macro_data = json.loads(required_files["macro"].read_text(encoding="utf-8"))
        sector_data = json.loads(required_files["sector"].read_text(encoding="utf-8"))
        stock_data = json.loads(required_files["stock"].read_text(encoding="utf-8"))
        review_data = json.loads(required_files["review"].read_text(encoding="utf-8"))
    except Exception as exc:
        return None, [f"读取产物失败: {exc}"]

    now = datetime.now()
    macro_out = macro_data.get("output", {})
    decisions = review_data.get("decisions", [])
    eliminated = review_data.get("eliminated", [])

    # 构建 top_buys（通过的候选股）
    # stock_reviewer/service.py 的 decisions 是嵌套结构：
    # {"candidate": {...}, "stage1": {...}, "stage2": {...}, "decision": {...}}
    # action 映射必须与 stock-picker.md 一致：通过=买入信号，观望=持有/观望，淘汰=卖出
    _ACTION_MAP = {
        "通过": "buy",
        "buy": "buy",
        "持有": "hold",
        "hold": "hold",
        "观望": "hold",
        "淘汰": "sell",
        "sell": "sell",
    }
    top_buys = []
    for d in decisions:
        candidate = d.get("candidate", {})
        stage1 = d.get("stage1_risks", {})
        stage2 = d.get("stage2", {})
        decision = d.get("decision", {})
        action = decision.get("action", "")
        passed = decision.get("passed", False)
        # 只要审核通过（passed=true）就纳入日报
        if passed:
            signal = _ACTION_MAP.get(action, "hold")
            reason = candidate.get("reason", "")
            # 优化点10：signal与reason必须一致
            # 如果reason含"观望"但signal是buy，需要修正
            if "观望" in reason and signal == "buy":
                signal = "hold"
            top_buys.append({
                "code": decision.get("code") or candidate.get("code", ""),
                "name": decision.get("name") or candidate.get("name", ""),
                "signal": signal,
                "score": candidate.get("composite_score", 0),
                "price": candidate.get("entry_price"),
                "discovery_price": candidate.get("entry_price"),
                "target_price": stage2.get("target_range_10d", [None, None]),
                "stop_loss_price": decision.get("stop_loss_price") or stage2.get("ma20"),
                "reason": reason,
                "expected_return_pct": stage2.get("reward_pct"),
                "falsification": stage2.get("falsification", ""),
                "stage1_risks": {
                    "h1_st": stage1.get("h1_st", False),
                    "h2_limit_down": stage1.get("h2_limit_down", False),
                    "h3_negative_news": stage1.get("h3_negative_news", False),
                    "h4_fund_outflow": stage1.get("h4_fund_outflow", False),
                },
            })

    # 构建 risk alerts（优化点11：从review的stage1_risks和eliminated映射）
    alerts = []
    # 从通过的decisions中提取stage1风险
    for d in decisions:
        candidate = d.get("candidate", {})
        stage1 = d.get("stage1_risks", {})
        decision = d.get("decision", {})
        code = candidate.get("code", "")
        name = candidate.get("name", "")
        risk_flags = []
        if stage1.get("h1_st"):
            risk_flags.append("ST风险")
        if stage1.get("h2_limit_down"):
            risk_flags.append("跌停风险")
        if stage1.get("h3_negative_news"):
            risk_flags.append("负面新闻")
        if stage1.get("h4_fund_outflow"):
            risk_flags.append("资金流出")
        if risk_flags:
            alerts.append({
                "level": "warning",
                "category": "stage1_data_risk",
                "message": f"{name}({code}): 数据风险 - {', '.join(risk_flags)}",
                "codes": [code],
                "stage": "stage1",
            })
    # 从eliminated中提取风险
    for e in eliminated:
        e_candidate = e.get("candidate", {})
        e_decision = e.get("decision", {})
        e_stage1 = e.get("stage1_risks", {})
        code = e_candidate.get("code", "")
        name = e_candidate.get("name", "")
        hard_flags = e_decision.get("hard_flags", [])
        soft_flags = e_decision.get("soft_flags", [])
        all_flags = hard_flags + soft_flags
        if all_flags:
            alerts.append({
                "level": "critical" if hard_flags else "warning",
                "category": e_decision.get("action", "淘汰"),
                "message": f"{name}({code}): 淘汰原因 - {', '.join(all_flags)}",
                "codes": [code],
                "stage": "stage2",
            })

    # 构建 recommendations
    recommendations = []
    for d in decisions:
        candidate = d.get("candidate", {})
        stage2 = d.get("stage2", {})
        decision = d.get("decision", {})
        recommendations.append({
            "code": decision.get("code") or candidate.get("code", ""),
            "name": decision.get("name") or candidate.get("name", ""),
            "action": decision.get("action", ""),
            "odds": stage2.get("rr", ""),
            "target_price": stage2.get("target_range_10d", [None, None]),
            "stop_loss_price": decision.get("stop_loss_price") or stage2.get("ma20"),
            "discovery_price": candidate.get("entry_price"),
            "reason": candidate.get("reason", ""),
        })

    rating = macro_out.get("rating", "中性")
    position = macro_out.get("position_coefficient", 0.5)
    market_bias = "bullish" if rating == "偏多" else "bearish" if rating == "偏空" else "neutral"
    direction_map = {
        "bullish": {"1": "up", "5": "up", "20": "up"},
        "neutral": {"1": "flat", "5": "flat", "20": "flat"},
        "bearish": {"1": "down", "5": "down", "20": "down"},
    }

    # 构建 router_report（HTML模板依赖）
    router_report = {
        "macro": {
            "macro_rating": rating,
            "alpha": position,
            "emotion_stage": macro_out.get("emotion_stage", "unknown"),
            "bullish_prob": _parse_prob(macro_out.get("bull_prob", "30%")),
        },
        "source_reconciliation": {
            "宏观数据": {"source": "agent_macro", "status": "ok" if macro_data else "missing"},
            "板块数据": {"source": "agent_sector", "status": "ok" if sector_data else "missing"},
            "个股数据": {"source": "agent_stock", "status": "ok" if stock_data else "missing"},
            "审核数据": {"source": "agent_review", "status": "ok" if review_data else "missing"},
        },
    }

    snapshot = {
        "analysis_date": analysis_date,
        "generated_at": now.isoformat(),
        "router_report": router_report,
        "macro": {
            "alpha": position,
            "macro_score": 0.0,
            "liquidity_signals": 0,
            "emotion_stage": macro_out.get("emotion_stage", "unknown"),
            "emotion_multiplier": 1.0,
            "bullish_prob": _parse_prob(macro_out.get("bull_prob", "30%")),
            "details": {
                "key_drivers": macro_out.get("key_drivers", []),
                "key_risks": macro_out.get("key_risks", []),
                "macro_input_rating": rating,
                "sector_count": len(sector_data.get("sectors", [])),
                "stock_count": len(stock_data.get("stocks", [])),
                "review_count": len(decisions),
                "index_forecasts": macro_out.get("index_forecasts", {}),
                "five_dimensions": macro_out.get("five_dimensions", {}),
            },
        },
        "sector_analysis": {
            "sectors": sector_data.get("sectors", []),
            "excluded": sector_data.get("excluded", []),
            "macro_input": sector_data.get("macro_input", {}),
            "source": "agent_sector",
        },
        "cycle": {
            "phase": macro_out.get("cycle_phase", "unknown"),
            "phase_name": macro_out.get("cycle_phase_name", "基于宏观评级推导"),
            "score": macro_out.get("cycle_score", 50.0),
            "confidence": macro_out.get("cycle_confidence", 0.0),
            "position_range": [position, position],
            "suggestion": "周期定位基于宏观五维框架推导",
        },
        "signals": {
            "total_count": len(decisions),
            "signal_counts": {
                "strong_buy": sum(1 for d in decisions if d.get("decision", {}).get("action") == "通过"),
                "buy": sum(1 for d in decisions if d.get("decision", {}).get("action") in ("buy", "buy")),
                "hold": sum(1 for d in decisions if d.get("decision", {}).get("action") in ("hold", "持有")),
                "reduce": sum(1 for d in decisions if d.get("decision", {}).get("action") in ("观望", "reduce")),
                "sell": sum(1 for d in decisions if d.get("decision", {}).get("action") in ("淘汰", "sell")),
            },
            "cycle_phase": None,
            "cycle_phase_name": None,
            "suggested_total_position": [position, position],
            "top_buys": top_buys,
            "updated_at": now.isoformat(),
            "source": "agent_products",
        },
        "risk": {
            "total_alerts": len(alerts),
            "critical_count": sum(1 for a in alerts if a.get("level") == "critical"),
            "warning_count": sum(1 for a in alerts if a.get("level") == "warning"),
            "alerts": alerts,
        },
        "forecast": {
            "market_bias": market_bias,
            "bias_score": 0,
            "expected_direction": direction_map.get(market_bias, direction_map["neutral"]),
            "focus_codes": [d.get("decision", {}).get("code", "") for d in decisions if d.get("decision", {}).get("action") in ("通过", "buy")],
            "benchmark_symbol": "sh000001",
            "suggested_position_base": position,
            "suggested_position_corrected": position,
            "correction_notes": ["基于Agent产物构建，由orchestrator自动组装"],
            "reference_prices": {},
            "derivation": {
                "macro_basis": f"宏观评级{macro_out.get('rating','中性')} → 仓位系数{position} → 市场偏向{market_bias}",
                "key_drivers_summary": macro_out.get("key_drivers", [])[:2] if macro_out.get("key_drivers") else [],
                "key_risks_summary": macro_out.get("key_risks", [])[:2] if macro_out.get("key_risks") else [],
                "index_forecasts": macro_out.get("index_forecasts", {}),
                "direction_logic": f"{market_bias}: 1日/5日/20日方向统一为{direction_map.get(market_bias, direction_map['neutral'])['1']}",
                "signal_source": "stock_reviewer.decisions",
            },
        },
        "feedback_context": {
            "adjustments_generated_at": None,
            "samples_used": 0,
            "notes": [],
        },
        "recommendations": recommendations,
        "errors": [],
    }
    return snapshot, []


def run_report_stage(analysis_date: str, progress: ProgressMonitor, heartbeat: Optional[HeartbeatMonitor] = None) -> bool:
    _safe_print("\n" + "=" * 60)
    _safe_print(f"📄 Step 6/6: 汇总日报 ({analysis_date})")
    _safe_print("=" * 60)
    progress.update("report", "汇总日报（含回测修正）")

    try:
        from agent_runtime.daily_commander.pipeline import build_snapshot, save_snapshot
        from agent_runtime.analysis_logging import ProcessContext

        context = ProcessContext(analysis_date=analysis_date, task_name="daily_commander")

        # ----------------------------------------------------------------------
        # 五阶段工作流注册（orchestrator 作为总指挥，简化执行）
        # ----------------------------------------------------------------------
        context.register_workflow_stage("research", {"action": "read_upstream_products", "products_checked": ["macro", "sector", "stock", "review", "backtest"]})
        context.register_workflow_stage("plan", {"action": "determine_report_structure", "has_products": True})
        context.register_workflow_stage("execute", {"action": "build_and_save_snapshot"})

        # 优先从Agent产物构建快照，缺失时fallback到本地直接构建
        snapshot, missing = build_snapshot_from_products(analysis_date)
        if snapshot is None:
            _safe_print(f"  ⚠️ Agent产物缺失: {missing}，fallback到本地构建...")
            snapshot = build_snapshot(context=context)
        else:
            _safe_print(f"  ✅ 已从Agent产物构建快照（macro/sector/stock/review）")

        # 读取回测修正产物，将反馈建议注入日报快照
        backtest_path = PRODUCTS_DIR / f"backtest_{analysis_date}.json"
        if backtest_path.exists():
            try:
                backtest_data = json.loads(backtest_path.read_text(encoding="utf-8"))
                adjustments = backtest_data.get("key_adjustments", [])
                module_scores = backtest_data.get("module_scores", {})
                hit_rate = backtest_data.get("hit_rate")
                if snapshot is not None:
                    snapshot["feedback_context"] = {
                        "adjustments_generated_at": backtest_data.get("analysis_date"),
                        "samples_used": backtest_data.get("samples_used", 0),
                        "hit_rate": hit_rate,
                        "module_scores": module_scores,
                        "key_adjustments": adjustments,
                        "notes": [a.get("reason", "") for a in adjustments],
                    }
                    _safe_print(f"  ✅ 已集成回测反馈: {len(adjustments)} 条修正建议")
            except Exception as exc:
                _safe_print(f"  ⚠️ 读取回测产物失败: {exc}")
        else:
            _safe_print("  ⚠️ 回测产物不存在，日报将不包含回测修正建议")

        output_path = save_snapshot(snapshot, context=context)

        context.register_workflow_stage("verify", {"action": "validate_snapshot", "output_path": str(output_path)})
        context.register_workflow_stage("document", {"action": "save_and_finalize", "output_path": str(output_path)})

        _safe_print(f"  ✅ 日报已保存: {output_path}")
        progress.mark_complete("report")
        if heartbeat:
            heartbeat.beat("日报已保存（含回测修正），流程完成")

        context.log_trace(
            service="daily_commander",
            stage="report_saved",
            payload={"output_path": str(output_path), "from_products": snapshot is not None},
        )
        context.update_current(
            title="日报汇总完成",
            summary_lines=[
                f"日报路径: {output_path}",
                f"产物来源: {'Agent产物' if snapshot is not None else '本地构建'}"
            ],
        )
        context.finalize()
        return True
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as exc:
        _safe_print(f"  ❌ 汇总报告失败: {exc}")
        return False
    except Exception as exc:
        _safe_print(f"  ❌ 汇总报告失败 (未预期错误): {exc}")
        return False


def run_backtest_stage(analysis_date: str, progress: ProgressMonitor, heartbeat: Optional[HeartbeatMonitor] = None) -> bool:
    """启动回测修正Agent作为独立Kimi CLI进程（第5步，在report之前）。"""
    _safe_print("\n" + "=" * 60)
    _safe_print(f"🔄 Step 5/6: 回测修正Agent ({analysis_date})")
    _safe_print("=" * 60)
    progress.update("backtest", "回测修正")

    # 回测Agent需要历史分析快照来评估历史推荐表现，不是当日snapshot
    snapshot_dir = Path("backtest/results/daily_analysis")
    historical_snapshots = list(snapshot_dir.glob("*.json")) if snapshot_dir.exists() else []
    # 排除latest.json等非日期文件
    historical_snapshots = [p for p in historical_snapshots if p.stem not in ("latest",) and len(p.stem) == 10]
    if not historical_snapshots:
        _safe_print("  ⚠️ 无历史分析快照，跳过回测修正（首次运行或历史数据缺失）")
        progress.mark_complete("backtest")
        return True

    try:
        snapshot_dir = Path("backtest/results/daily_analysis")
        context = {
            "analysis_date": analysis_date,
            "agent_type": "backtest_feedback",
            "task": "backtest_feedback",
            "snapshot_dir": str(snapshot_dir),
            "output_file": str(PRODUCTS_DIR / f"backtest_{analysis_date}.json"),
            "instructions": "读取历史分析快照（backtest/results/daily_analysis/），按每日状态机跟踪推荐表现，输出修正建议。同时将关键修正建议摘要写入 data/products/backtest_YYYY-MM-DD.json。",
            "required_reads": [
                {"path": ".kimi/skills/workflow-discipline/FIVE_STAGE_TEMPLATE.md", "reason": "五阶段工作流通用规范"},
                {"path": ".kimi/skills/workflow-discipline/AGENT_COMMON_TEMPLATE.md", "reason": "Agent通用执行规范"},
                {"path": "data/summary/repeated-error-playbook.md", "reason": "历史上本Agent曾犯过的错误"},
            ],
            "upstream_products": [
                {"agent": "stock_reviewer", "path": str(PRODUCTS_DIR / f"review_{analysis_date}.json"), "contract": ["decisions", "eliminated"]},
            ],
            "downstream_contract": {
                "required_fields": ["key_adjustments", "module_scores"],
                "optional_fields": ["hit_rate", "samples_used"],
                "downstream_agent": "report",
            },
            "scripts": {
                "verify": "python -m agent_runtime.scripts.verify_cli",
                "save_verified": "python -m agent_runtime.scripts.save_verified_cli",
            },
            "data_sources": ["ai_inference", "browser_verified", "search_verified"],
            "rate_limit_seconds": 2,
        }
        run_agent("backtest", analysis_date, context)
        product = wait_for_product("backtest", analysis_date, heartbeat=heartbeat)
        if product is None:
            _safe_print("  ⚠️ 回测修正Agent未生成标准产物，检查 backtest/results/daily_feedback/")
        else:
            _safe_print(f"  ✅ 回测修正产物就绪: {product.name}")
        progress.mark_complete("backtest")
        return True
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as exc:
        _safe_print(f"  ⚠️ 回测修正失败: {exc}")
        progress.mark_complete("backtest")
        return True
    except Exception as exc:
        _safe_print(f"  ⚠️ 回测修正失败 (未预期错误): {exc}")
        progress.mark_complete("backtest")
        return True


# =============================================================================
# Reviewer → Picker 反向传播反馈
# =============================================================================

PICKER_FEEDBACK_PATH = STATE_DIR / "picker_feedback.json"


def _write_picker_feedback(analysis_date: str, review_product: Dict[str, Any]) -> None:
    """根据 review 产物计算淘汰率，写入反馈文件供下次 picker 参考。"""
    decisions = review_product.get("decisions", [])
    eliminated = review_product.get("eliminated", [])
    total = len(decisions)
    eliminated_count = len(eliminated)
    passed_count = sum(1 for d in decisions if d.get("decision", {}).get("passed"))
    elimination_rate = eliminated_count / total if total > 0 else 0.0

    feedback = {
        "last_analysis_date": analysis_date,
        "total_candidates": total,
        "passed_count": passed_count,
        "eliminated_count": eliminated_count,
        "elimination_rate": round(elimination_rate, 2),
        "suggestion": "relax_thresholds" if elimination_rate > 0.8 else "maintain",
        "timestamp": datetime.now().isoformat(),
    }
    try:
        PICKER_FEEDBACK_PATH.write_text(json.dumps(feedback, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _load_picker_feedback() -> Optional[Dict[str, Any]]:
    """读取上次 reviewer 反馈（供 picker 参考）。"""
    if not PICKER_FEEDBACK_PATH.exists():
        return None
    try:
        return json.loads(PICKER_FEEDBACK_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


# =============================================================================
# 用户输入解析
# =============================================================================

def parse_user_input(user_text: str) -> Dict[str, Any]:
    import re
    result: Dict[str, Any] = {"mode": "full", "stocks": [], "sectors": []}
    codes = re.findall(r"\b\d{6}\b", user_text)
    if codes:
        result["stocks"] = codes
        result["mode"] = "specified_stocks"
    if "板块" in user_text:
        m = re.search(r"板块[\s:：]*(\S+)", user_text)
        if m:
            result["sectors"] = [m.group(1)]
            result["mode"] = "specified_sectors"
    # 精确匹配宏观模式：要求以"宏观"开头或独立出现"仅宏观"/"宏观分析"
    macro_only_patterns = ["仅宏观", "宏观分析", "宏观单独", "只看宏观"]
    if any(p in user_text for p in macro_only_patterns):
        result["mode"] = "macro_only"
    elif user_text.strip() == "宏观":
        result["mode"] = "macro_only"
    return result


# =============================================================================
# 主入口
# =============================================================================

def run_orchestration(
    analysis_date: Optional[str] = None,
    user_input: str = "",
) -> bool:
    from analysis.trading_calendar import is_a_share_trade_day, get_previous_trade_day

    if analysis_date is None:
        from datetime import date as _date
        today = _date.today()
        if not is_a_share_trade_day(today):
            prev = get_previous_trade_day(today, include_current=False)
            analysis_date = prev.isoformat() if prev else today.isoformat()
        else:
            analysis_date = today.isoformat()

    _safe_print("\n" + "╔" + "═" * 58 + "╗")
    _safe_print(f"║{'A股每日行情分析 - 串行Agent调度 (模式B)':^58}║")
    _safe_print(f"║{'分析日期: ' + analysis_date:^58}║")
    _safe_print("╚" + "═" * 58 + "╝")

    # 清理当日旧产物（确保每次完整执行都是干净的）
    for agent_type in ("macro", "sector", "stock", "review", "backtest"):
        old_product = PRODUCTS_DIR / f"{agent_type}_{analysis_date}.json"
        if old_product.exists():
            old_product.unlink()
            _safe_print(f"  🧹 清理旧产物: {old_product.name}")
    old_state = STATE_DIR / f"state_{analysis_date}.json"
    if old_state.exists():
        old_state.unlink()
        _safe_print(f"  🧹 清理旧状态: {old_state.name}")

    # 工作流纪律检查
    research_file = PROGRESS_DIR / f"research_{analysis_date}.json"
    plan_file = PROGRESS_DIR / f"plan_{analysis_date}.md"
    if not research_file.exists():
        _safe_print("⚠️ 工作流纪律：未检测到调研产物。建议先执行调研再启动分析。")
    if not plan_file.exists():
        _safe_print("⚠️ 工作流纪律：未检测到规划文件。建议先设置 Todo List。")

    # 启动前清理
    cleanup_expired_files()

    # 检测 Kimi CLI
    try:
        _detect_kimi_cli()
        _safe_print(f"✅ Kimi CLI 已找到: {KIMI_CLI}")
    except RuntimeError as exc:
        _safe_print(f"❌ {exc}")
        return False

    parsed = parse_user_input(user_input)
    mode = parsed["mode"]
    _safe_print(f"\n📋 用户输入解析: 模式={mode}, 个股={parsed['stocks']}, 板块={parsed['sectors']}")

    state_machine = AnalysisStateMachine(analysis_date)
    progress = ProgressMonitor(analysis_date)
    heartbeat = HeartbeatMonitor(interval_seconds=30)

    _safe_print(f"\n🔄 当前状态: {state_machine.state}")
    _safe_print(f"🔄 下一步: {state_machine.get_next_step()}")

    # Step 1: 宏观
    if state_machine.state in ("idle",):
        if mode in ("full", "macro_only", "specified_sectors", "specified_stocks"):
            if run_macro_stage(analysis_date, progress, heartbeat):
                state_machine.transition("macro_done")

    if mode == "macro_only":
        _safe_print("\n✅ 宏观分析完成")
        return True

    # Step 2: 板块
    if state_machine.state in ("idle", "macro_done"):
        if mode in ("full", "specified_sectors"):
            if run_sector_stage(analysis_date, progress, heartbeat):
                state_machine.transition("sector_done")

    # Step 3: 个股
    if state_machine.state in ("idle", "macro_done", "sector_done"):
        if mode in ("full", "specified_stocks", "specified_sectors"):
            if run_stock_stage(analysis_date, progress, heartbeat):
                state_machine.transition("stock_done")

    # Step 4: 审核
    if state_machine.state in ("idle", "macro_done", "sector_done", "stock_done"):
        if mode in ("full", "specified_stocks", "specified_sectors"):
            if run_review_stage(analysis_date, progress, heartbeat):
                state_machine.transition("review_done")

    # Step 5: 回测修正（独立CLI进程，在report之前执行）
    if state_machine.state in ("idle", "macro_done", "sector_done", "stock_done", "review_done"):
        if run_backtest_stage(analysis_date, progress, heartbeat):
            state_machine.transition("backtest_done")

    # Step 6: 汇总（包含回测修正反馈）
    if state_machine.state in ("idle", "macro_done", "sector_done", "stock_done", "review_done", "backtest_done"):
        if run_report_stage(analysis_date, progress, heartbeat):
            state_machine.transition("report_done")

    elapsed = (datetime.now() - progress.start_time).total_seconds()
    _safe_print("\n" + "╔" + "═" * 58 + "╗")
    _safe_print(f"║{'分析流程完成':^58}║")
    _safe_print(f"║{'总耗时: ' + str(int(elapsed // 60)) + '分' + str(int(elapsed % 60)) + '秒':^58}║")
    _safe_print(f"║{'状态: ' + state_machine.state:^58}║")
    _safe_print("╚" + "═" * 58 + "╝")

    return state_machine.state == "report_done"


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="A股每日行情分析串行调度器 (强制模式B)")
    parser.add_argument("--date", type=str, help="分析日期，如 2026-05-08")
    parser.add_argument("--input", type=str, default="", help="用户输入文本")
    args = parser.parse_args()

    success = run_orchestration(analysis_date=args.date, user_input=args.input)
    sys.exit(0 if success else 1)
