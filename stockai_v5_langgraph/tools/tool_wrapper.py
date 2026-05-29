"""
MCP Tool Wrapper
基于架构方案 v5.1 设计，Pre → Execute → Post 生命周期
"""

from typing import Any, Callable, Dict, Tuple
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ToolCallRecord:
    """工具调用记录"""
    tool_name: str
    args: Dict[str, Any]
    result: Any = None
    error: str = ""
    pre_check_passed: bool = False
    post_check_passed: bool = False
    duration_ms: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


class ToolWrapper:
    """
    MCP 工具 Wrapper：每个工具都有 pre_check 和 post_check。
    实现三层 Hook 架构中的 Layer 2。
    """

    def __init__(
        self,
        name: str,
        func: Callable,
        pre_check: Callable = None,
        post_check: Callable = None,
        experience_reminder: Callable = None,
    ):
        self.name = name
        self.func = func
        self.pre_check = pre_check
        self.post_check = post_check
        self.experience_reminder = experience_reminder
        self.call_history: list[ToolCallRecord] = []

    def invoke(self, **kwargs) -> Tuple[bool, Any, str]:
        """
        完整生命周期：pre -> execute -> post -> log

        Returns:
            (success, result, message)
        """
        record = ToolCallRecord(tool_name=self.name, args=kwargs)
        start_time = datetime.now()

        # === Pre Check ===
        if self.pre_check:
            passed, msg = self.pre_check(**kwargs)
            record.pre_check_passed = passed
            if not passed:
                record.error = f"Pre-check failed: {msg}"
                self._log(record, start_time)
                return False, None, record.error

        # === Execute ===
        try:
            result = self.func(**kwargs)
            record.result = result
        except Exception as e:
            record.error = str(e)
            self._log(record, start_time)
            return False, None, f"Execution failed: {e}"

        # === Post Check ===
        if self.post_check:
            passed, msg = self.post_check(result=result, **kwargs)
            record.post_check_passed = passed
            if not passed:
                record.error = f"Post-check failed: {msg}"
                self._log(record, start_time)
                return False, result, record.error

        self._log(record, start_time)
        return True, result, ""

    def _log(self, record: ToolCallRecord, start_time: datetime):
        """记录调用日志"""
        record.duration_ms = (datetime.now() - start_time).total_seconds() * 1000
        self.call_history.append(record)

    def get_experience(self, **kwargs) -> str:
        """基于历史调用经验生成提醒"""
        if not self.experience_reminder:
            return ""
        return self.experience_reminder(self.call_history, **kwargs)

    def get_stats(self) -> Dict[str, Any]:
        """获取工具调用统计"""
        total = len(self.call_history)
        if total == 0:
            return {"total": 0, "success_rate": 0, "avg_duration_ms": 0}

        success = sum(1 for r in self.call_history if not r.error)
        avg_duration = sum(r.duration_ms for r in self.call_history) / total

        return {
            "total": total,
            "success": success,
            "failed": total - success,
            "success_rate": success / total,
            "avg_duration_ms": avg_duration,
        }
