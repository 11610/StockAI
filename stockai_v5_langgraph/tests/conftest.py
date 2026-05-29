"""
Pytest 全局配置
"""

import pytest


@pytest.fixture(autouse=True)
def setup_test_env():
    """每个测试前的设置"""
    import os
    os.makedirs("data/checkpoint", exist_ok=True)
    os.makedirs("data/eval", exist_ok=True)
    yield
