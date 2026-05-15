# 重复错误处理手册

- 本卡片由运行期错误日志自动维护。
- 只有同一错误键累计达到 3 次及以上，才会固化到这里，供后续 Agent 优先执行固定流程。
- 详细原始事件回看：.github/process/log/errors/error_events.jsonl 与 .github/process/log/errors/error_registry.json

## stock_picker.price_history_fetch_failed

- 次数：43
- 最近模块：stock_picker::_load_price_history
- 最近分析日：2026-05-10
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：无法生成技术面快照，该候选将被跳过。
- 固定流程：历史行情拉取失败时直接跳过该候选，不让单股数据错误中断整轮选股。

## stock_picker.sector_constituents_fetch_failed

- 次数：15
- 最近模块：stock_picker::load_sector_constituents
- 最近分析日：2026-04-30
- 最近错误：HTTPSConnectionPool(host='17.push2.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/clist/get?pn=1&pz=100&po=1&np=1&ut=bd1d9ddb04089700cf9c27f6f7426281&fltt=2&invt=2&fid=f3&fs=m%3A90+t%3A2+f%3A%2150&fields=f1%2Cf2%2Cf3%2Cf4%2Cf5%2Cf6%2Cf7%2Cf8%2Cf9%2Cf10%2Cf12%2Cf13%2Cf14%2Cf15%2Cf16%2Cf17%2Cf18%2Cf20%2Cf21%2Cf23%2Cf24%2Cf25%2Cf26%2Cf22%2Cf33%2Cf11%2Cf62%2Cf128%2Cf136%2Cf115%2Cf152%2Cf124%2Cf107%2Cf104%2Cf105%2Cf140%2Cf141%2Cf207%2Cf208%2Cf209%2Cf222 (Caused by ProxyError('Cannot connect to proxy.', RemoteDisconnected('Remote end closed connection without response')))
- 影响：该板块成分股获取失败，板块将被跳过。
- 固定流程：成分股接口失败时将板块标记为 partial 并跳过，不重复在同一轮选股里强行重试。

## stock_reviewer.fund_flow_fetch_failed

- 次数：6
- 最近模块：stock_reviewer::_load_fund_flow_5d
- 最近分析日：2026-05-10
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：主力资金序列缺失，H4 与资金面审核只能降级处理。
- 固定流程：资金流接口失败时保留资金缺失标记，不默认通过，不重复在同一轮审核里强行重试。

## stock_reviewer.news_fetch_failed

- 次数：5
- 最近模块：stock_reviewer::_load_news_titles
- 最近分析日：2026-04-30
- 最近错误：Expecting value: line 1 column 1 (char 0)
- 影响：新闻标题缺失，催化剂与风险核验需标记为人工确认。
- 固定流程：新闻接口失败时统一标记为数据缺失与催化剂不明，不默认通过。

## stock_reviewer.price_history_fetch_failed

- 次数：5
- 最近模块：stock_reviewer::_load_price_history
- 最近分析日：2026-04-30
- 最近错误：HTTPSConnectionPool(host='push2his.eastmoney.com', port=443): Max retries exceeded with url: /api/qt/stock/kline/get?fields1=f1%2Cf2%2Cf3%2Cf4%2Cf5%2Cf6&fields2=f51%2Cf52%2Cf53%2Cf54%2Cf55%2Cf56%2Cf57%2Cf58%2Cf59%2Cf60%2Cf61%2Cf116&ut=7eea3edcaed734bea9cbfc24409ed989&klt=101&fqt=1&secid=1.688605&beg=20260130&end=20260430 (Caused by ProxyError('Cannot connect to proxy.', RemoteDisconnected('Remote end closed connection without response')))
- 影响：阶段1与V4快照缺失，该候选仅能按缺数逻辑处理。
- 固定流程：历史行情获取失败时保留缺数标记，不默认通过，不让单股历史行情错误中断整轮审核。
