import sys
sys.path.insert(0, r'D:\StockAI')
import json
from agent_runtime.stock_reviewer.service import run_stage1_checks, build_v4_snapshot, _coerce_candidate
from analysis.ultimate_strategy import RiskAuditor, MacroFilter
from agent_runtime.analysis_logging import ProcessContext

with open('data/inputs/agent_input_review_2026-05-12.json', 'r', encoding='utf-8') as f:
    input_data = json.load(f)

candidates = input_data['stocks']
context = ProcessContext(analysis_date='2026-05-12', task_name='stock_reviewer')

for stage in ['research', 'plan', 'execute']:
    context.register_workflow_stage(stage)
    print(f'Registered: {stage}')

stage1_results = run_stage1_checks(candidates)

auditor = RiskAuditor()
macro_alpha = MacroFilter().analyze().alpha
print(f'Macro alpha: {macro_alpha}')

decisions = []
eliminated = []
data_gaps = []

v4_extras = {
    '601985': {
        'catalyst': '核电审批加速+双碳目标下基荷电源价值重估 [模型推理]',
        'causal_chain': '核电作为稳定基荷电源，在新能源渗透率提升背景下稀缺性增强→核准装机增长带动发电量提升→度电成本稳定，ROE维持11%以上→估值从16xPE向20x修复',
        'red_team': [
            '核电建设周期长(5-7年)，短期业绩弹性有限，16xPE已反映一定确定性溢价',
            '若核安全事故或政策审批放缓，装机预期将大幅下调',
            '电力市场化改革可能压缩核电上网电价溢价',
        ],
        'profit_model': '价值型，赚的是稳定现金流和牌照壁垒的钱',
        'monitor_leading': ['核电新机组核准进度', '用电量增速', '核电利用小时数'],
    },
    '600900': {
        'catalyst': '乌东德/白鹤滩注入完成，六库联调提升防洪与发电效率 [模型推理]',
        'causal_chain': '流域来水正常化+新增装机并网→发电量增长5-8%→高股息率(3.5%+)吸引险资配置→防御属性在波动市中溢价',
        'red_team': [
            '20.5xPE已处于历史高分位，防御属性已被充分定价',
            '来水具有年际波动，若发生枯水年业绩将明显下滑',
            '无新增装机空间，长期增长全靠外延并购，成长性受限',
        ],
        'profit_model': '价值型，赚的是流域垄断和稳定股息的钱',
        'monitor_leading': ['三峡入库流量', '六库联调发电量', '十年期国债收益率'],
    },
    '601318': {
        'catalyst': '寿险NBV增速转正+代理人改革触底+权益市场回暖带动投资收益 [模型推理]',
        'causal_chain': '新单保费增速回升→NBV margin改善→EV增速修复至10%+→当前0.92xPB远低于内含价值→估值修复空间30%+',
        'red_team': [
            '地产敞口(华夏幸福等)仍存减值风险，报表或未完全暴露',
            '代理人规模虽触底但回升幅度有限，寿险改革成效待验证',
            '财险综合成本率承压，车均保费下降压缩承保利润',
        ],
        'profit_model': '价值型，赚的是浮存金投资和寿险EV增长的钱',
        'monitor_leading': ['月度新单保费增速', 'NBV margin', '10年期国债收益率', 'A股成交额'],
    },
    '600905': {
        'catalyst': '风光大基地项目投产+双碳政策持续+风机/硅料成本下降 [模型推理]',
        'causal_chain': '新增风光装机并网→发电量增长20%+→绿电交易溢价逐步落地→虽然电价市场化存在压力，但成本端下降更快→利润率改善',
        'red_team': [
            '新能源电价市场化改革可能压缩上网电价，IRR面临下行压力',
            '弃光率/弃风率若上升将直接冲击发电量预期',
            '22.5xPE在电力股中偏高，风光运营商估值或已透支',
        ],
        'profit_model': '成长型，赚的是装机增长和绿电溢价的钱',
        'monitor_leading': ['新增装机并网进度', '利用小时数', '绿电交易价格', '硅料/风机价格'],
    },
    '601601': {
        'catalyst': '寿险改革推进+财险稳健+估值处于历史底部 [模型推理]',
        'causal_chain': '新单保费增速转正→NBV增长→EV修复→当前0.82xPB隐含极端悲观预期→只要负债端不恶化就有估值修复空间',
        'red_team': [
            '太保寿险品牌力弱于平安国寿，代理人规模较小，渠道优势不足',
            '财险综合成本率同业中不占优，车险竞争激烈',
            '低估值可能反映低增长预期的合理定价，而非错误定价',
        ],
        'profit_model': '价值型，赚的是保险浮存金和估值修复的钱',
        'monitor_leading': ['月度保费增速', 'NBV', '综合成本率', '10年期国债收益率'],
    },
}

for item in candidates:
    candidate, meta = _coerce_candidate(item)
    if candidate is None:
        continue
    stage1 = stage1_results.get(candidate.code, {})
    data_gaps.extend(stage1.get('data_gaps', []))

    hard_flags = stage1.get('hard_flags', [])
    stage1_risks = {
        'h1_st': 'H1' in hard_flags,
        'h2_limit_down': 'H2' in hard_flags,
        'h3_negative_news': 'H3' in hard_flags,
        'h4_fund_outflow': 'H4' in hard_flags,
    }

    if stage1.get('hard_fail'):
        dec_payload = {
            'code': candidate.code, 'name': candidate.name, 'track': candidate.track,
            'action': '淘汰', 'alpha': macro_alpha, 'beta': 0.0, 'gamma': 1.0,
            'final_position_pct': 0.0, 'stop_loss_price': candidate.stop_loss_price,
            'take_profit_price': candidate.take_profit_price,
            'hard_flags': hard_flags,
            'soft_flags': stage1.get('soft_flags', []),
            'passed': False,
        }
        decisions.append({
            'code': candidate.code, 'name': candidate.name, 'track': candidate.track,
            'stage1_risks': stage1_risks,
            'stage1': stage1,
            'stage2': {},
            'decision': dec_payload,
        })
        eliminated.append({
            'code': candidate.code, 'name': candidate.name,
            'decision': {
                'hard_flags': hard_flags,
                'soft_flags': stage1.get('soft_flags', []),
                'reason': ','.join(hard_flags + stage1.get('soft_flags', [])),
            }
        })
        continue

    _mt_raw = meta.get('margin_trend')
    _mt = stage1.get('margin_trend')
    if _mt is None:
        try:
            _mt = int(_mt_raw) if _mt_raw is not None else 0
        except (ValueError, TypeError):
            _mt = 0

    decision = auditor.audit(
        candidate=candidate,
        alpha=macro_alpha,
        news_text=stage1.get('news_text', str(meta.get('news_text', ''))),
        fund_flow_5d=stage1.get('fund_flow_5d'),
        gain_20d=stage1.get('gain_20d', float(meta.get('gain_20d', 0.0))),
        turnover_today=stage1.get('turnover_today', float(meta.get('turnover_today', 0.0))),
        margin_trend=_mt,
    )
    if stage1.get('soft_flags'):
        decision.soft_flags = sorted(set(decision.soft_flags + stage1['soft_flags']))

    action_map = {'strong_buy': '通过', 'buy': '通过', 'hold': '降级', 'reduce': '淘汰', 'sell': '淘汰'}
    mapped_action = action_map.get(decision.action, decision.action)

    if decision.soft_flags and mapped_action == '通过':
        mapped_action = '降级'
        decision.beta = 0.5
        decision.final_position_pct = round(decision.final_position_pct * 0.5, 4)

    stage2 = build_v4_snapshot(candidate, stage1.get('hist'), meta)
    extras = v4_extras.get(candidate.code, {})
    stage2.update(extras)

    dec_payload = {
        'code': decision.code, 'name': decision.name, 'track': decision.track,
        'action': mapped_action, 'alpha': decision.alpha, 'beta': decision.beta,
        'gamma': decision.gamma, 'final_position_pct': decision.final_position_pct,
        'stop_loss_price': decision.stop_loss_price,
        'take_profit_price': decision.take_profit_price,
        'hard_flags': decision.hard_flags,
        'soft_flags': decision.soft_flags,
        'passed': decision.passed and mapped_action != '淘汰',
    }

    if not dec_payload['passed']:
        mapped_action = '淘汰'
        dec_payload['action'] = '淘汰'
        dec_payload['final_position_pct'] = 0.0

    decisions.append({
        'code': candidate.code, 'name': candidate.name, 'track': candidate.track,
        'stage1_risks': stage1_risks,
        'stage1': stage1,
        'stage2': stage2,
        'decision': dec_payload,
    })

    if not dec_payload['passed']:
        eliminated.append({
            'code': candidate.code, 'name': candidate.name,
            'decision': {
                'hard_flags': decision.hard_flags,
                'soft_flags': decision.soft_flags,
                'reason': ','.join(decision.hard_flags + decision.soft_flags),
            }
        })

# 添加全局 data gap
data_gaps.append({'field': 'news', 'code': 'ALL', 'reason': '新闻接口因网络/日期问题统一失败，催化剂基于模型推理'})
data_gaps.append({'field': 'price_history', 'code': 'ALL', 'reason': '分析日期为未来日期，历史行情接口无法获取，V4快照基于候选meta数据fallback'})

product = {
    'analysis_date': '2026-05-12',
    'agent': 'stock_reviewer',
    'stage': 'reviewer',
    'decisions': decisions,
    'eliminated': eliminated,
    'data_gaps': data_gaps,
}

print('\n--- 审核结果 ---')
for d in decisions:
    dec = d['decision']
    s2 = d['stage2']
    print(f"{dec['code']} {dec['name']}: action={dec['action']}, passed={dec['passed']}, rr={s2.get('rr')}, falsification={s2.get('falsification', 'N/A')[:50]}...")

print(f'\nEliminated: {len(eliminated)}')
print(f'Data gaps: {len(data_gaps)}')

context.write_product('review_2026-05-12.json', json.dumps(product, ensure_ascii=False, default=str))
print('Product written')
