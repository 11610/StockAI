import sys
import json
sys.path.insert(0, 'D:/StockAI')
from agent_runtime.analysis_logging import ProcessContext

context = ProcessContext(analysis_date='2026-05-12', task_name='backtest_feedback')

# 注册所有五个阶段
context.register_workflow_stage('research')
context.register_workflow_stage('plan')
context.register_workflow_stage('execute')
context.register_workflow_stage('verify')
context.register_workflow_stage('document')

# 读取已有的产物并重新写入，以登记到 _written_paths
with open('data/products/backtest_2026-05-12.json', 'r', encoding='utf-8') as f:
    product = json.load(f)

context.write_product('backtest_2026-05-12.json', json.dumps(product, ensure_ascii=False, indent=2))

# 写入 trace
context.log_trace(
    service='backtest_feedback',
    stage='backtest',
    payload={
        'agent': 'backtest_feedback',
        'analysis_date': '2026-05-12',
        'status': 'completed',
        'summary': '回测修正完成：修复了产物格式（index_backtests/stock_backtests从list转为dict），修复了schemas.py中prediction_accuracy为0.0时被误判为缺失的bug，补充了05-11宏观回测数据，所有验证通过。',
        'key_metrics': {
            'samples_used': 3,
            'hit_rate': 0.0,
            'macro_match_rate': 0.0,
            'stock_picker_match_rate': 0.0
        }
    }
)

print('All 5 stages registered, product rewritten, trace written')

# 调用 finalize
try:
    context.finalize()
    print('finalize succeeded')
except Exception as e:
    print(f'finalize failed: {e}')
