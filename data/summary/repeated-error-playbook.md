# 重复错误处理手册

- 本卡片由运行期错误日志自动维护。
- 只有同一错误键累计达到 3 次及以上，才会固化到这里，供后续 Agent 优先执行固定流程。
- 详细原始事件回看：data/logs/errors/error_events.jsonl 与 data/logs/errors/error_registry.json

## akshare_index_spot

- 次数：20
- 最近模块：macro_analyst::data_fetch
- 最近分析日：2026-05-12
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：stock_zh_index_spot_em 在 3 次重试后仍失败
- 固定流程：先记录错误并走保守 fallback，不重复执行原失败路径。

## browser_index_spot_fallback

- 次数：11
- 最近模块：macro_analyst::data_fetch
- 最近分析日：2026-05-12
- 最近错误：akshare_index_spot_failed_browser_fallback
- 影响：akshare 指数行情获取失败，已降级到浏览器抓取
- 固定流程：先记录错误并走保守 fallback，不重复执行原失败路径。

## orchestrator.macro_failed

- 次数：6
- 最近模块：orchestrator_macro::agent_execution
- 最近分析日：2026-05-12
- 最近错误：宏观Agent超时
- 影响：macro Agent执行失败
- 固定流程：检查Agent日志和产物文件

## orchestrator.sector_failed

- 次数：4
- 最近模块：orchestrator_sector::agent_execution
- 最近分析日：2026-05-11
- 最近错误：sector 进程启动失败，退出码: 2，日志: D:\StockAI\data\logs\orchestrator_subprocess\sector_20260511_213152_902027.log
- 影响：sector Agent执行失败
- 固定流程：检查Agent日志和产物文件

## orchestrator.stock_failed

- 次数：3
- 最近模块：orchestrator_stock::agent_execution
- 最近分析日：2026-05-12
- 最近错误：个股Agent超时
- 影响：stock Agent执行失败
- 固定流程：检查Agent日志和产物文件

## sector_scout.board_hist_fetch_failed

- 次数：183
- 最近模块：sector_scout::_sector_hist_features
- 最近分析日：2026-05-12
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：板块历史行情获取失败，无法计算启动天数和累计涨幅。
- 固定流程：akshare失败时返回中性默认值，记录data_gap。

## sector_scout.board_list_fetch_failed

- 次数：13
- 最近模块：sector_scout::scan_strong_sectors
- 最近分析日：2026-05-12
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：板块列表获取失败，尝试浏览器降级。
- 固定流程：akshare失败时降级到Playwright抓取板块列表。

## sector_scout.fund_flow_fetch_failed

- 次数：13
- 最近模块：sector_scout::scan_strong_sectors
- 最近分析日：2026-05-12
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：板块资金流向获取失败，资金流向评分将使用中性默认值。
- 固定流程：记录data_gap，使用中性评分继续扫描。

## stock_picker.board_catalog_concept_fetch_failed

- 次数：23
- 最近模块：stock_picker::load_board_catalogs
- 最近分析日：2026-05-14
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：在线板块清单拉取失败，尝试降级到上游产物。
- 固定流程：akshare失败时降级到上游sector产物或指标仓库缓存。

## stock_picker.board_catalog_industry_fetch_failed

- 次数：23
- 最近模块：stock_picker::load_board_catalogs
- 最近分析日：2026-05-14
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：在线板块清单拉取失败，尝试降级到上游产物。
- 固定流程：akshare失败时降级到上游sector产物或指标仓库缓存。

## stock_picker.fundamental_analysis_failed

- 次数：4
- 最近模块：stock_picker::_build_candidate_result
- 最近分析日：2026-05-11
- 最近错误：'代码'
- 影响：基本面分析失败，候选保留但估值锚降级为空。
- 固定流程：基本面或利润测算失败时降级为空估值锚，保留技术面候选，不中断整轮选股。

## stock_picker.price_history_fetch_failed

- 次数：13
- 最近模块：stock_picker::_load_price_history
- 最近分析日：2026-05-12
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：无法生成技术面快照，尝试浏览器降级。
- 固定流程：akshare失败时降级到Playwright抓取。

## stock_picker.sector_constituents_fetch_failed

- 次数：43
- 最近模块：stock_picker::load_sector_constituents
- 最近分析日：2026-05-14
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：该板块在线成分股获取失败，已跳过该板块。
- 固定流程：宁缺毋滥：找不到就跳过，不使用缓存或兜底。

## stock_reviewer.candidate_review_failed

- 次数：5
- 最近模块：stock_reviewer::review_candidates
- 最近分析日：2026-05-12
- 最近错误：int() argument must be a string, a bytes-like object or a number, not 'NoneType'
- 影响：该候选审核失败，已跳过。
- 固定流程：单股审核失败时记录错误并跳过，不中断整轮审核。

## stock_reviewer.news_fetch_failed

- 次数：66
- 最近模块：stock_reviewer::_load_news_titles
- 最近分析日：2026-05-14
- 最近错误：Expecting value: line 1 column 1 (char 0)
- 影响：新闻标题缺失，催化剂与风险核验需标记为人工确认。
- 固定流程：新闻接口失败时统一标记为数据缺失与催化剂不明，不默认通过。

## stock_reviewer.price_history_fetch_failed

- 次数：65
- 最近模块：stock_reviewer::_load_price_history
- 最近分析日：2026-05-14
- 最近错误：('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))
- 影响：阶段1与V4快照缺失，该候选仅能按缺数逻辑处理。
- 固定流程：历史行情获取失败时保留缺数标记，不默认通过，不让单股历史行情错误中断整轮审核。
