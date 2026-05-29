"""自定义 TDD 测试框架 —— 不依赖 pytest，基于 asyncio 和标准库 assert"""
import asyncio
import traceback
import sys
from typing import List, Tuple
from dataclasses import dataclass, field


@dataclass
class TestResult:
    name: str
    passed: bool
    error: str = ""
    duration_ms: float = 0.0


class TestSuite:
    """测试套件基类。子类中以 test_ 开头的方法会被自动收集为测试用例。"""

    def run(self) -> List[TestResult]:
        results = []
        for name in dir(self):
            if name.startswith("test_"):
                method = getattr(self, name)
                if callable(method):
                    results.append(self._run_single(name, method))
        return results

    def _run_single(self, name: str, method) -> TestResult:
        import time
        start = time.perf_counter()
        try:
            # setUp
            if hasattr(self, "setUp") and callable(getattr(self, "setUp")):
                self.setUp()

            if asyncio.iscoroutinefunction(method):
                asyncio.get_event_loop().run_until_complete(method())
            else:
                method()

            # tearDown
            if hasattr(self, "tearDown") and callable(getattr(self, "tearDown")):
                self.tearDown()

            duration = (time.perf_counter() - start) * 1000
            return TestResult(name=name, passed=True, duration_ms=duration)
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            return TestResult(
                name=name, passed=False,
                error=f"{type(e).__name__}: {e}\n{traceback.format_exc()}",
                duration_ms=duration
            )


def run_all_tests(suite_classes: List[type]) -> Tuple[int, int, List[TestResult]]:
    """运行所有测试套件，返回 (通过数, 失败数, 详细结果)"""
    all_results = []
    passed = 0
    failed = 0

    for cls in suite_classes:
        suite = cls()
        results = suite.run()
        all_results.extend(results)
        for r in results:
            if r.passed:
                passed += 1
            else:
                failed += 1

    return passed, failed, all_results


def print_report(passed: int, failed: int, results: List[TestResult]):
    """打印测试报告"""
    print("=" * 60)
    print("StockAI v5.1 TDD 测试报告")
    print("=" * 60)

    for r in results:
        status = "PASS" if r.passed else "FAIL"
        print(f"  [{status}] {r.name} ({r.duration_ms:.1f}ms)")
        if not r.passed:
            for line in r.error.split("\n")[:5]:
                print(f"         {line}")

    print("-" * 60)
    total = passed + failed
    print(f"总计: {total} 个测试, {passed} 通过, {failed} 失败")
    if failed == 0:
        print("全部通过！")
    print("=" * 60)
    return failed == 0
