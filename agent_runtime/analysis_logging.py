"""Shared runtime logging helpers for stock analysis agents."""

from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


ROOT_DIR = Path(__file__).resolve().parents[1]

# 数据目录迁移到项目根目录的 data/ 文件夹，不再写入 .github/process/
# 保留 .github/process/ 作为只读参考
DATA_DIR = ROOT_DIR / "data"
PROCESS_DIR = DATA_DIR
TRACE_DIR = DATA_DIR / "logs" / "stock_decision_traces"
ERROR_DIR = DATA_DIR / "logs" / "errors"
SUMMARY_DIR = DATA_DIR / "summary"
ERROR_EVENTS_PATH = ERROR_DIR / "error_events.jsonl"
ERROR_REGISTRY_PATH = ERROR_DIR / "error_registry.json"
ERROR_PLAYBOOK_PATH = SUMMARY_DIR / "repeated-error-playbook.md"


class ProcessComplianceError(RuntimeError):
    """当 Agent 绕过过程文件机制时抛出，强制阻断执行。"""


def _generate_run_id(task_name: str) -> str:
    """生成唯一运行ID：{task_name}_{HHMMSS}_{4位随机hex}。"""
    ts = datetime.now().strftime("%H%M%S")
    rand = secrets.token_hex(2)
    return f"{task_name}_{ts}_{rand}"


def _compute_data_hash(data: Dict[str, Any]) -> str:
    """计算指标数据的稳定哈希，用于一致性审核。"""
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


@dataclass
class ProcessContext:
    """多 Agent 协作的上下文句柄。所有子 Agent 必须持有此对象，
    并在运行前后通过它读写过程文件，否则视为绕过核心基础设施。

    中间产物隔离规则（新增）：
    - 每次运行生成唯一 run_id，中间产物写入 data/tmp/runs/{run_id}/ 隔离
    - 指标数据写入 data/indicators/{type}/{date}/，支持跨运行一致性审核
    - 最终产物仍写入 data/products/（覆盖式，保持简单）
    """

    analysis_date: str
    task_name: str
    tmp_dir: Path = field(default_factory=lambda: DATA_DIR / "tmp")
    products_dir: Path = field(default_factory=lambda: DATA_DIR / "products")
    log_dir: Path = field(default_factory=lambda: DATA_DIR / "logs")
    summary_dir: Path = field(default_factory=lambda: DATA_DIR / "summary")
    indicators_dir: Path = field(default_factory=lambda: DATA_DIR / "indicators")
    run_id: str = field(default="", repr=False)
    _written_paths: set[str] = field(default_factory=set, repr=False)
    _stage_tokens: Dict[str, Dict[str, Any]] = field(default_factory=dict, repr=False)

    # 多Agent强制编排的必需阶段
    REQUIRED_STAGES: list[str] = field(default_factory=lambda: ["macro", "sector", "picker", "reviewer"], repr=False)

    # 五阶段工作流：调研→规划→执行→验收→文档
    WORKFLOW_STAGES: list[str] = field(
        default_factory=lambda: ["research", "plan", "execute", "verify", "document"],
        repr=False,
    )
    _workflow_tokens: Dict[str, Dict[str, Any]] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if not self.run_id:
            self.run_id = _generate_run_id(self.task_name)
        self._ensure_dirs()

    # -------------------------------------------------------------------------
    # 目录管理
    # -------------------------------------------------------------------------

    def _ensure_dirs(self) -> None:
        for d in (self.tmp_dir, self.products_dir, self.log_dir, self.summary_dir, TRACE_DIR, ERROR_DIR, self.indicators_dir):
            d.mkdir(parents=True, exist_ok=True)
        # 确保运行隔离目录存在
        self.run_dir.mkdir(parents=True, exist_ok=True)

    @property
    def run_dir(self) -> Path:
        """本次运行的隔离目录：data/tmp/runs/{run_id}/"""
        return self.tmp_dir / "runs" / self.run_id

    # -------------------------------------------------------------------------
    # 多Agent阶段编排
    # -------------------------------------------------------------------------

    def register_stage(self, stage_name: str, payload: Optional[Dict[str, Any]] = None) -> None:
        """子Agent service 执行完成后调用，登记本阶段已真实执行。"""
        self._stage_tokens[stage_name] = {
            "registered_at": datetime.now().isoformat(),
            "payload": payload or {},
        }

    def require_stages(self, required: Optional[list[str]] = None) -> None:
        """最终落盘前调用：检查必需阶段是否全部真实执行，否则阻断。"""
        required = required or self.REQUIRED_STAGES
        missing = [s for s in required if s not in self._stage_tokens]
        if missing:
            executed = list(self._stage_tokens.keys())
            raise ProcessComplianceError(
                f"[{self.task_name}] 多Agent执行检查失败：缺少必需阶段 {missing}。"
                f"已执行阶段: {executed}。"
                f"总指挥必须在当前会话中按序调用：macro → sector → picker → reviewer。"
                f"严禁单Agent角色扮演替代多Agent协作。"
            )

    def get_stage_report(self) -> Dict[str, Any]:
        """获取阶段执行报告。"""
        return {
            "stages": dict(self._stage_tokens),
            "required": self.REQUIRED_STAGES,
            "complete": all(s in self._stage_tokens for s in self.REQUIRED_STAGES),
        }

    # -------------------------------------------------------------------------
    # 五阶段工作流强制合规（调研→规划→执行→验收→文档）
    # -------------------------------------------------------------------------

    def register_workflow_stage(self, stage_name: str, payload: Optional[Dict[str, Any]] = None) -> None:
        """注册五阶段工作流中某个阶段已完成。

        阶段顺序：research → plan → execute → verify → document
        """
        if stage_name not in self.WORKFLOW_STAGES:
            raise ProcessComplianceError(
                f"[{self.task_name}] 无效的工作流阶段: {stage_name}。"
                f"合法阶段: {self.WORKFLOW_STAGES}"
            )
        self._workflow_tokens[stage_name] = {
            "registered_at": datetime.now().isoformat(),
            "payload": payload or {},
        }

    def require_workflow_stage(self, stage_name: str) -> None:
        """进入某阶段前调用：检查前置阶段是否已完成，否则阻断。

        例如：进入 plan 前必须已完成 research；进入 execute 前必须已完成 plan。
        """
        if stage_name not in self.WORKFLOW_STAGES:
            raise ProcessComplianceError(
                f"[{self.task_name}] 无效的工作流阶段: {stage_name}。"
                f"合法阶段: {self.WORKFLOW_STAGES}"
            )
        idx = self.WORKFLOW_STAGES.index(stage_name)
        if idx == 0:
            return  # research 是第一阶段，无需前置
        prev_stage = self.WORKFLOW_STAGES[idx - 1]
        if prev_stage not in self._workflow_tokens:
            raise ProcessComplianceError(
                f"[{self.task_name}] 工作流合规检查失败: 进入 '{stage_name}' 前必须先完成 '{prev_stage}'。"
                f"已注册阶段: {list(self._workflow_tokens.keys())}。"
                f"严禁跳过阶段！必须按序: research → plan → execute → verify → document。"
            )

    def get_workflow_report(self) -> Dict[str, Any]:
        """获取五阶段工作流执行报告。"""
        return {
            "workflow_stages": dict(self._workflow_tokens),
            "required_sequence": self.WORKFLOW_STAGES,
            "complete": all(s in self._workflow_tokens for s in self.WORKFLOW_STAGES),
        }

    # -------------------------------------------------------------------------
    # 过程文件写入（tmp / product）
    # -------------------------------------------------------------------------

    def write_tmp(self, filename: str, content: str) -> Path:
        """强制写入 tmp/（原子写入），并登记到 _written_paths。

        注意：此方法写入 data/tmp/ 根目录，用于简单的跨运行共享临时文件。
        如需运行隔离，请使用 write_run_tmp()。
        """
        self._ensure_dirs()
        path = self.tmp_dir / filename
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        tmp_path.write_text(content, encoding="utf-8")
        tmp_path.replace(path)
        self._written_paths.add(str(path.resolve()))
        return path

    def write_run_tmp(self, filename: str, content: str) -> Path:
        """强制写入运行隔离目录（原子写入），并登记到 _written_paths。

        写入路径: data/tmp/runs/{run_id}/{filename}
        适用于：子agent产物、运行期中间数据、不需要跨运行共享的文件。
        """
        self._ensure_dirs()
        path = self.run_dir / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        tmp_path.write_text(content, encoding="utf-8")
        tmp_path.replace(path)
        self._written_paths.add(str(path.resolve()))
        return path

    def write_product(self, filename: str, content: str) -> Path:
        """强制写入 products/（Agent产物目录，原子写入），并登记到 _written_paths。"""
        self._ensure_dirs()
        path = self.products_dir / filename
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        tmp_path.write_text(content, encoding="utf-8")
        tmp_path.replace(path)
        self._written_paths.add(str(path.resolve()))
        return path

    def require_tmp(self, filename: str) -> Path:
        """下游 Agent 调用：若上游未写入指定 tmp 文件，直接抛异常阻断。"""
        path = self.tmp_dir / filename
        if not path.exists():
            raise ProcessComplianceError(
                f"[{self.task_name}] 必须先从上游 Agent 接收 {path.name}。"
                f"请确认上游 Agent 已调用 context.write_tmp('{filename}', ...)。"
            )
        return path

    # -------------------------------------------------------------------------
    # 指标数据仓库（支持跨运行一致性审核）
    # -------------------------------------------------------------------------

    def write_indicator(
        self,
        indicator_type: str,
        data_date: str,
        indicator_key: str,
        data: Dict[str, Any],
        source: str,
        is_realtime: bool = False,
    ) -> Path:
        """写入指标数据到指标仓库，支持后续跨运行一致性审核。

        参数：
            indicator_type: 指标类型，如 "macro_cpi", "stock_hist", "sector_flow", "margin"
            data_date: 数据所属日期（不是运行日期），如 "2026-05-12"
            indicator_key: 指标标识，如 "000001", "半导体板块"
            data: 指标数据字典
            source: 数据来源，如 "akshare.stock_zh_a_hist", "browser.eastmoney"
            is_realtime: 是否为实时变化数据（如盘中价格），跳过一致性审核

        写入路径: data/indicators/{indicator_type}/{data_date}/{indicator_key}.json
        """
        self._ensure_dirs()
        indicator_dir = self.indicators_dir / indicator_type / data_date
        indicator_dir.mkdir(parents=True, exist_ok=True)

        payload = {
            "data": data,
            "meta": {
                "source": source,
                "is_realtime": is_realtime,
                "fetched_at": datetime.now().isoformat(),
                "run_id": self.run_id,
                "task_name": self.task_name,
                "data_hash": _compute_data_hash(data),
            },
        }

        path = indicator_dir / f"{indicator_key}.json"
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        tmp_path.replace(path)
        self._written_paths.add(str(path.resolve()))
        return path

    def read_indicator(
        self,
        indicator_type: str,
        data_date: str,
        indicator_key: str,
        audit: bool = True,
    ) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
        """读取指标数据，可选进行跨运行一致性审核。

        参数：
            indicator_type: 指标类型
            data_date: 数据所属日期
            indicator_key: 指标标识
            audit: 是否进行一致性审核（默认True）

        返回：
            (data_dict, audit_report)
            - data_dict: 纯数据部分（不含meta），不存在则返回None
            - audit_report: 审核报告，包含一致性检查结果
        """
        path = self.indicators_dir / indicator_type / data_date / f"{indicator_key}.json"

        if not path.exists():
            return None, {
                "status": "missing",
                "path": str(path),
                "message": "指标数据尚未缓存，需要重新获取。",
            }

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            return None, {
                "status": "corrupted",
                "path": str(path),
                "message": f"指标文件损坏: {exc}",
            }

        data = payload.get("data", {})
        meta = payload.get("meta", {})

        # 如果不是实时数据且启用审核，检查是否有其他运行写入的不同版本
        audit_report: Dict[str, Any] = {
            "status": "ok",
            "cached_by_run": meta.get("run_id"),
            "cached_at": meta.get("fetched_at"),
            "source": meta.get("source"),
            "is_realtime": meta.get("is_realtime", False),
        }

        if audit and not meta.get("is_realtime", False):
            # 查找同一指标的所有历史版本（按修改时间排序）
            indicator_dir = self.indicators_dir / indicator_type / data_date
            all_versions: List[Tuple[Path, str, str]] = []
            if indicator_dir.exists():
                for p in indicator_dir.glob("*.json"):
                    if p.name == f"{indicator_key}.json":
                        continue  # 跳过当前文件
                    # 检查是否有 _v{N} 后缀的历史版本
                    if "_v" in p.stem and p.stem.startswith(indicator_key):
                        try:
                            hist = json.loads(p.read_text(encoding="utf-8"))
                            all_versions.append((p, hist.get("meta", {}).get("data_hash", ""), hist.get("meta", {}).get("run_id", "")))
                        except Exception:
                            pass

            current_hash = meta.get("data_hash", "")
            discrepancies: List[Dict[str, Any]] = []

            for v_path, v_hash, v_run_id in all_versions:
                if v_hash and v_hash != current_hash:
                    discrepancies.append({
                        "version_path": str(v_path),
                        "run_id": v_run_id,
                        "hash_mismatch": True,
                    })

            if discrepancies:
                audit_report["status"] = "discrepancy_detected"
                audit_report["discrepancies"] = discrepancies
                audit_report["warning"] = (
                    f"指标 {indicator_type}/{data_date}/{indicator_key} 在不同运行中数据不一致。"
                    f"当前运行({self.run_id})与历史版本存在差异，建议人工复核。"
                )
                # 写入审核日志
                self._write_audit_log(indicator_type, data_date, indicator_key, current_hash, discrepancies)
            else:
                audit_report["status"] = "consistent"
                audit_report["message"] = "指标数据与历史版本一致。"
        elif meta.get("is_realtime", False):
            audit_report["status"] = "realtime_skipped"
            audit_report["message"] = "实时数据跳过一致性审核。"

        return data, audit_report

    def _write_audit_log(
        self,
        indicator_type: str,
        data_date: str,
        indicator_key: str,
        current_hash: str,
        discrepancies: List[Dict[str, Any]],
    ) -> Path:
        """写入指标一致性审核日志。"""
        audit_path = self.indicators_dir / indicator_type / data_date / "_audit.log"
        entry = {
            "timestamp": datetime.now().isoformat(),
            "run_id": self.run_id,
            "indicator_key": indicator_key,
            "current_hash": current_hash,
            "discrepancies": discrepancies,
        }
        with audit_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return audit_path

    # -------------------------------------------------------------------------
    # 日志与错误记录
    # -------------------------------------------------------------------------

    def log_trace(self, service: str, stage: str, payload: Dict[str, Any]) -> Path:
        """强制记录推理日志到 log/stock_decision_traces/。"""
        self._ensure_dirs()
        return log_reasoning_event(service, stage, payload, self.analysis_date)

    def log_error(
        self,
        service: str,
        stage: str,
        error: Any,
        error_key: str | None = None,
        context: Dict[str, Any] | None = None,
        impact: str | None = None,
        workflow_fix: str | None = None,
    ) -> Dict[str, Any]:
        """强制记录错误事件到 log/errors/。"""
        self._ensure_dirs()
        return record_error_event(
            service=service,
            stage=stage,
            error=error,
            analysis_date=self.analysis_date,
            error_key=error_key,
            context=context,
            impact=impact,
            workflow_fix=workflow_fix,
        )

    # -------------------------------------------------------------------------
    # 升级与汇总
    # -------------------------------------------------------------------------

    def promote_tmp_to_summary(self, tmp_filename: str, summary_filename: str, title: str = "") -> Path:
        """tmp 完成后升格为 summary 卡片。

        规则：
        1. 读取 tmp 文件内容
        2. 提取稳定结论（不超过 500 字）
        3. 写入 summary/ 目录
        4. 删除 tmp 文件（完成升格）
        """
        self._ensure_dirs()
        # 优先从运行隔离目录查找，再从根目录查找
        tmp_path = self.run_dir / tmp_filename
        if not tmp_path.exists():
            tmp_path = self.tmp_dir / tmp_filename
        if not tmp_path.exists():
            raise ProcessComplianceError(
                f"[{self.task_name}] tmp 文件 {tmp_filename} 不存在，无法升格为 summary。"
            )

        content = tmp_path.read_text(encoding="utf-8")
        summary_content = content[:500] if len(content) > 500 else content
        if title:
            summary_content = f"# {title}\n\n{summary_content}\n\n---\n\n- 来源 tmp: {tmp_filename}\n- 升格时间: {datetime.now().isoformat()}\n"

        summary_path = self.summary_dir / summary_filename
        summary_path.write_text(summary_content, encoding="utf-8")
        self._written_paths.add(str(summary_path.resolve()))

        tmp_path.unlink()
        return summary_path

    def update_current(self, title: str = "", summary_lines: list[str] | None = None) -> Path:
        """把本次 Agent 执行摘要追加到 current.md。"""
        self._ensure_dirs()
        current_path = self.summary_dir / "current.md"

        lines = [
            f"\n## [{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {self.task_name} (run: {self.run_id})",
        ]
        if title:
            lines.append(f"\n**{title}**")
        if summary_lines:
            for line in summary_lines:
                lines.append(f"- {line}")

        if self._stage_tokens:
            lines.append(f"\n**已执行阶段**: {', '.join(self._stage_tokens.keys())}")

        products = [p for p in self._written_paths if "data/products/" in p]
        if products:
            lines.append(f"**产物**: {', '.join(products)}")

        tmps = [p for p in self._written_paths if "data/tmp/" in p]
        if tmps:
            lines.append(f"**tmp**: {', '.join(tmps)}")

        indicators = [p for p in self._written_paths if "data/indicators/" in p]
        if indicators:
            lines.append(f"**指标缓存**: {', '.join(indicators)}")

        entry = "\n".join(lines) + "\n"

        if current_path.exists():
            current_path.write_text(current_path.read_text(encoding="utf-8") + entry, encoding="utf-8")
        else:
            header = "# 当前状态\n\n- 本文件由 ProcessContext.update_current() 自动维护。\n- 只追加最新执行摘要，不写大段原始输出。\n"
            current_path.write_text(header + entry, encoding="utf-8")

        return current_path

    def finalize(self) -> None:
        """Agent 结束前调用：
        1. 确认五阶段工作流已完成（research→plan→execute→verify→document）
        2. 确认至少写入了 tmp/products 或 log 或 indicators
        3. 自动把执行摘要追加到 current.md
        否则视为绕过机制。
        """
        missing_workflow = [s for s in self.WORKFLOW_STAGES if s not in self._workflow_tokens]
        if missing_workflow:
            completed = list(self._workflow_tokens.keys())
            raise ProcessComplianceError(
                f"[{self.task_name}] 工作流合规检查失败：缺少阶段 {missing_workflow}。"
                f"已完成阶段: {completed}。"
                f"必须按序完成: research → plan → execute → verify → document。"
            )
        if not self._written_paths:
            raise ProcessComplianceError(
                f"[{self.task_name}]  Agent 运行结束但未写入任何过程文件。"
                f"必须在运行中至少调用一次 write_tmp() / write_run_tmp() / write_product() / write_indicator() / log_trace()。"
            )
        self.update_current()


def resolve_analysis_date(value: Any = None) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        text = value.strip()
        if len(text) == 8 and text.isdigit():
            return f"{text[:4]}-{text[4:6]}-{text[6:8]}"
        if "T" in text:
            return text.split("T", 1)[0]
        return text[:10]
    return date.today().isoformat()


def _json_default(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    return str(value)


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def _load_error_registry() -> Dict[str, Dict[str, Any]]:
    if not ERROR_REGISTRY_PATH.exists():
        return {}
    try:
        payload = json.loads(ERROR_REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if isinstance(payload, dict):
        return payload
    return {}


def _save_error_registry(registry: Dict[str, Dict[str, Any]]) -> None:
    _ensure_parent(ERROR_REGISTRY_PATH)
    ERROR_REGISTRY_PATH.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2, default=_json_default),
        encoding="utf-8",
    )


def _write_repeated_error_playbook(registry: Dict[str, Dict[str, Any]]) -> None:
    promoted = [
        (error_key, entry)
        for error_key, entry in sorted(registry.items())
        if int(entry.get("count", 0)) >= 3
    ]

    lines = [
        "# 重复错误处理手册",
        "",
        "- 本卡片由运行期错误日志自动维护。",
        "- 只有同一错误键累计达到 3 次及以上，才会固化到这里，供后续 Agent 优先执行固定流程。",
        "- 详细原始事件回看：data/logs/errors/error_events.jsonl 与 data/logs/errors/error_registry.json",
    ]

    if not promoted:
        lines.extend([
            "",
            "- 当前还没有达到 3 次阈值的重复错误。",
        ])
    else:
        for error_key, entry in promoted:
            lines.extend([
                "",
                f"## {error_key}",
                "",
                f"- 次数：{entry.get('count', 0)}",
                f"- 最近模块：{entry.get('service', 'unavailable')}::{entry.get('stage', 'unavailable')}",
                f"- 最近分析日：{entry.get('analysis_date', 'unavailable')}",
                f"- 最近错误：{entry.get('last_message', 'unavailable')}",
                f"- 影响：{entry.get('impact', 'unavailable')}",
                f"- 固定流程：{entry.get('workflow_fix') or '先记录错误并走保守 fallback，不重复执行原失败路径。'}",
            ])

    _ensure_parent(ERROR_PLAYBOOK_PATH)
    ERROR_PLAYBOOK_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _append_jsonl(path: Path, payload: Dict[str, Any]) -> Path:
    _ensure_parent(path)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, default=_json_default) + "\n")
    return path


def log_reasoning_event(
    service: str,
    stage: str,
    payload: Dict[str, Any],
    analysis_date: Any = None,
) -> Path:
    resolved_date = resolve_analysis_date(analysis_date)
    event = {
        "logged_at": datetime.now().isoformat(),
        "analysis_date": resolved_date,
        "service": service,
        "stage": stage,
        "payload": payload,
    }
    return _append_jsonl(TRACE_DIR / f"{resolved_date}.jsonl", event)


def record_error_event(
    service: str,
    stage: str,
    error: Any,
    analysis_date: Any = None,
    error_key: str | None = None,
    context: Dict[str, Any] | None = None,
    impact: str | None = None,
    workflow_fix: str | None = None,
) -> Dict[str, Any]:
    resolved_date = resolve_analysis_date(analysis_date)
    error_type = error.__class__.__name__ if isinstance(error, BaseException) else "RuntimeError"
    message = str(error)
    normalized_key = error_key or f"{service}.{stage}.{error_type}"

    registry = _load_error_registry()
    entry = registry.get(normalized_key, {})
    count = int(entry.get("count", 0)) + 1
    entry.update(
        {
            "count": count,
            "service": service,
            "stage": stage,
            "analysis_date": resolved_date,
            "last_seen": datetime.now().isoformat(),
            "last_message": message,
            "last_context": context or {},
            "impact": impact or entry.get("impact"),
            "workflow_fix": workflow_fix or entry.get("workflow_fix"),
        }
    )
    registry[normalized_key] = entry
    _save_error_registry(registry)
    _write_repeated_error_playbook(registry)

    event = {
        "logged_at": datetime.now().isoformat(),
        "analysis_date": resolved_date,
        "service": service,
        "stage": stage,
        "error_key": normalized_key,
        "error_type": error_type,
        "message": message,
        "context": context or {},
        "impact": impact,
        "workflow_fix": workflow_fix,
        "count": count,
        "threshold_reached": count >= 3,
    }
    _append_jsonl(ERROR_EVENTS_PATH, event)
    return event