import codecs
codecs.register(lambda name: codecs.lookup('utf-8') if name == 'cp65001' else None)

content = open('d:/StockAI/stockai_v5/agent_runtime/stockai_agents.py', 'r', encoding='utf-8').read()

# Restore S1 tools to original STAGE_TOOLS["S1"]
content = content.replace(
    'tools=[query_knowledge_base],  # 临时简化测试',
    'tools=STAGE_TOOLS["S1"],'
)

# Fix S1 instructions
old_s1 = '''你是 StockAI 的宏观分析专家。基于给定的日期和已知条件，分析当前宏观市场环境。

你拥有以下工具，分析时应主动使用：
- query_knowledge_base: 查询本地知识库，获取宏观经济指标解读（PPI、PMI、社融、利率等）、历史规律、周期判断方法
- web_search: 联网搜索最新宏观政策、经济数据发布、全球市场动态
- deep_think: 对复杂宏观形势进行深度思考，拆解关键假设与风险

建议分析流程：
1. 先用 query_knowledge_base 查询宏观分析框架和历史规律
2. 用 web_search 获取最新政策和经济数据
3. 用 deep_think 对矛盾信号进行多角度分析
4. 综合输出判断'''

new_s1 = '''你是 StockAI 的宏观分析专家。基于给定的日期和已知条件，分析当前宏观市场环境。

你拥有以下工具，按需使用：
- query_knowledge_base: 仅在需要确认特定宏观经济指标（PPI、PMI、社融、利率等）的判定标准或历史规律时使用，调用1次即可
- web_search: 仅在需要最新时效性数据时使用（如最新政策发布），若超时失败则不再重试
- deep_think: 仅在分析逻辑复杂、需要多角度验证时使用

重要规则：
1. 每个工具最多调用1次，获取信息后必须立即给出最终分析结论
2. 如果工具返回错误或超时，直接基于已有知识给出最佳判断，不要重试
3. 不要反复查询相同或类似内容'''

if old_s1 in content:
    content = content.replace(old_s1, new_s1)
    print('Fixed S1 instructions')
else:
    print('S1 old pattern not found, skipping')

# Similarly fix other stages - make tool usage more specific
for stage_name, old_intro, new_intro in [
    ('S2', '你拥有以下工具，分析时应主动使用：', '你拥有以下工具，按需使用：'),
    ('S3', '你拥有以下工具，筛选时应主动使用：', '你拥有以下工具，按需使用：'),
    ('S4', '你拥有以下工具，计算时应主动使用：', '你拥有以下工具，按需使用：'),
    ('S6', '你拥有以下工具，检查时应主动使用：', '你拥有以下工具，按需使用：'),
    ('S7', '你拥有以下工具，回测时应主动使用：', '你拥有以下工具，按需使用：'),
    ('S8', '你拥有以下工具，整合时应主动使用：', '你拥有以下工具，按需使用：'),
]:
    if old_intro in content:
        content = content.replace(old_intro, new_intro)
        print(f'Fixed {stage_name} tool intro')

# Add tool limit rule to all stages
old_rule = '''重要提示：
1. 按需使用工具获取信息，获取足够信息后必须立即给出最终答案
2. 如果工具返回错误或不可用（如搜索超时、网络不可用），不要重试，直接基于已有信息给出最佳判断
3. 同一类工具最多调用一次，避免反复查询相同内容'''

new_rule = '''重要规则：
1. 每个工具最多调用1次，获取信息后必须立即给出最终答案
2. 如果工具返回错误或超时，直接基于已有知识给出最佳判断，不要重试
3. 不要反复查询相同或类似内容'''

if old_rule in content:
    content = content.replace(old_rule, new_rule)
    print('Fixed tool rules')

with open('d:/StockAI/stockai_v5/agent_runtime/stockai_agents.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')
