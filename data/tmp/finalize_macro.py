# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, r'D:\StockAI')
from agent_runtime.analysis_logging import ProcessContext
from agent_runtime.verification import save_verified_data

context = ProcessContext(analysis_date='2026-05-12', task_name='macro_analyst')

# 在同一进程中注册所有五个阶段
context.register_workflow_stage('research', {'note': 'read input, previous product, browser verification'})
context.register_workflow_stage('plan', {'note': 'planned index forecasts and five dimensions'})
context.register_workflow_stage('execute', {'note': 'built complete product with 8 indices + 5 dimensions'})
context.register_workflow_stage('verify', {'note': 'schema validation + content quality validation passed'})
context.register_workflow_stage('document', {'note': 'writing product and verified data'})

# 保存浏览器核实后的准确数据
verified = [
    {
        'indicator_type': 'index_spot',
        'indicator_key': 'sh000001',
        'data': {'close': 4177.92, 'change_pct': -1.52, 'name': '上证指数'},
        'source': 'browser_verified',
        'is_realtime': False,
    },
    {
        'indicator_type': 'index_spot',
        'indicator_key': 'sz399006',
        'data': {'close': 3951.14, 'change_pct': -2.16, 'name': '创业板指'},
        'source': 'browser_verified',
        'is_realtime': False,
    },
    {
        'indicator_type': 'index_spot',
        'indicator_key': 'sz399001',
        'data': {'close': 15745.74, 'change_pct': -2.14, 'name': '深证成指'},
        'source': 'browser_verified',
        'is_realtime': False,
    },
    {
        'indicator_type': 'index_spot',
        'indicator_key': 'sh000300',
        'data': {'close': 4914.60, 'change_pct': -1.68, 'name': '沪深300'},
        'source': 'browser_verified',
        'is_realtime': False,
    },
    {
        'indicator_type': 'index_spot',
        'indicator_key': 'sh000905',
        'data': {'close': 8670.16, 'change_pct': -2.78, 'name': '中证500'},
        'source': 'browser_verified',
        'is_realtime': False,
    },
]
saved = save_verified_data(verified, context)
print(f'saved {len(saved)} verified items')

# finalize
context.finalize()
print('finalize completed')
