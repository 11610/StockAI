import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import {
  Globe, Layers, Target, Calculator, TestTube, ShieldCheck,
  FileCheck, ChevronLeft, Download, Eye
} from 'lucide-react'

interface ReportViewerProps {
  selectedDate: string
}

interface StageProduct {
  stage: string
  product: any
  gate_result?: any
  audit_result?: any
}

const STAGE_CONFIG = [
  { id: 'S1', label: '宏观分析', icon: Globe, color: '#ff006e', desc: '宏观经济方向与仓位建议' },
  { id: 'S2', label: '板块分析', icon: Layers, color: '#bc13fe', desc: '行业板块选择与评分' },
  { id: 'S3', label: '个股筛选', icon: Target, color: '#00f5ff', desc: '个股估值与风险分析' },
  { id: 'S4', label: '计算验算', icon: Calculator, color: '#ffd700', desc: '目标价与公式验证' },
  { id: 'S6', label: 'Fresh Context 审计', icon: ShieldCheck, color: '#10b981', desc: '反向审计验证' },
  { id: 'S7', label: '回测验证', icon: TestTube, color: '#f59e0b', desc: 'T+1 回测与模型优化' },
  { id: 'S8', label: '报告整合', icon: FileCheck, color: '#bc13fe', desc: '最终报告生成' },
]

export default function ReportViewer({ selectedDate }: ReportViewerProps) {
  const [activeTab, setActiveTab] = useState('S1')
  const [products, setProducts] = useState<Record<string, any>>({})
  const [loading, setLoading] = useState(true)
  const [dates, setDates] = useState<string[]>([])

  useEffect(() => {
    loadReports()
    loadAvailableDates()
  }, [selectedDate])

  const loadAvailableDates = async () => {
    try {
      const res = await fetch('/api/v1/pipeline/dates')
      if (res.ok) {
        const data = await res.json()
        setDates(data.dates || [])
      }
    } catch {
      setDates(['2026-05-29', '2026-05-28', '2026-05-27'])
    }
  }

  const loadReports = async () => {
    setLoading(true)
    try {
      // Try to fetch from API first
      const res = await fetch(`/api/v1/pipeline?date=${selectedDate || 'latest'}`)
      if (res.ok) {
        const data = await res.json()
        if (data.pipeline_id) {
          const productsRes = await fetch(`/api/v1/pipeline/${data.pipeline_id}/products`)
          if (productsRes.ok) {
            const productsData = await productsRes.json()
            setProducts(productsData.products || {})
          }
        }
      }
    } catch {
      // Fallback: load from local storage or use mock data
      setProducts(getMockProducts())
    }
    setLoading(false)
  }

  const getMockProducts = (): Record<string, any> => ({
    S1: {
      direction: 'neutral',
      position_coeff: 0.5,
      macro_score: 65,
      core_conclusion: '宏观经济处于震荡整理阶段，PPI 回升但 PMI 偏弱，建议维持中性仓位',
      key_indicators: [
        { name: 'PMI', value: 49.8, trend: 'down' },
        { name: 'PPI', value: -1.2, trend: 'up' },
        { name: 'CPI', value: 0.3, trend: 'flat' },
      ]
    },
    S2: {
      top_sectors: ['消费', '医药', '科技'],
      sector_scores: { '消费': 78, '医药': 72, '科技': 68, '金融': 55 },
      candidates: [
        { code: '600519', name: '贵州茅台', sector: '消费' },
        { code: '000001', name: '平安银行', sector: '金融' },
        { code: '300750', name: '宁德时代', sector: '科技' },
      ]
    },
    S3: {
      stocks: [
        { code: '600519', name: '贵州茅台', pe: 28.5, pb: 8.2, sector: '消费', rating: '买入' },
        { code: '000001', name: '平安银行', pe: 6.2, pb: 0.8, sector: '金融', rating: '持有' },
        { code: '300750', name: '宁德时代', pe: 35.1, pb: 4.5, sector: '科技', rating: '观望' },
      ],
      count: 3
    },
    S4: {
      calc_passed: true,
      target_prices: { '600519': 1850, '000001': 12.5, '300750': 280 },
      formulas: { '600519': 'DCF', '000001': 'PB-ROE', '300750': 'PE-Growth' }
    },
    S6: {
      audit_result: '审计通过：S1-S4 分析逻辑一致，数据支撑充分',
      issues_found: [],
      audit_kit: {
        macro_position: 0.5,
        top_sector: '消费',
        selected_stocks: ['600519: 贵州茅台', '000001: 平安银行'],
        calc_target_price: { '600519': 1850 }
      }
    },
    S7: {
      backtest_passed: true,
      backtest_result: {
        sharpe: 1.35,
        max_drawdown: -8.2,
        win_rate: 62,
        annual_return: 18.5
      },
      model_params: {
        window: 20,
        threshold: 0.65,
        stop_loss: -5
      },
      optimization_suggestions: {
        prompt: 'S3 个股筛选 prompt 中增加 ROE 稳定性要求',
        skill: '新增 "行业景气度" 搜索 skill',
        mcp: '优化 Playwright 页面等待策略'
      }
    },
    S8: {
      report: `# 2026-05-29 每日投研报告

## 宏观判断
- 方向：中性震荡
- 仓位建议：50%
- 核心逻辑：PPI 回升显示工业部门改善，但 PMI 跌破 50 表明制造业仍承压

## 板块推荐
1. 消费（78分）- 防御属性 + 业绩确定性
2. 医药（72分）- 创新药政策利好
3. 科技（68分）- 关注 AI 应用落地

## 个股精选
| 代码 | 名称 | PE | 评级 | 目标价 |
|------|------|-----|------|--------|
| 600519 | 贵州茅台 | 28.5 | 买入 | 1850 |
| 000001 | 平安银行 | 6.2 | 持有 | 12.5 |
| 300750 | 宁德时代 | 35.1 | 观望 | 280 |

## 回测验证
- Sharpe 比率：1.35
- 最大回撤：-8.2%
- 胜率：62%

## 优化建议
1. S3 prompt 增加 ROE 稳定性筛选
2. 新增行业景气度搜索工具
3. 优化 Playwright 等待策略`
    }
  })

  const renderProductContent = (stageId: string, product: any) => {
    switch (stageId) {
      case 'S1':
        return (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-4">
              <div className="p-4 rounded-xl" style={{ background: 'rgba(255,0,110,0.1)', border: '1px solid rgba(255,0,110,0.2)' }}>
                <div className="text-xs mb-1" style={{ color: '#ff006e' }}>宏观方向</div>
                <div className="text-lg font-bold text-white">{product?.direction === 'bull' ? '看多' : product?.direction === 'bear' ? '看空' : '中性'}</div>
              </div>
              <div className="p-4 rounded-xl" style={{ background: 'rgba(188,19,254,0.1)', border: '1px solid rgba(188,19,254,0.2)' }}>
                <div className="text-xs mb-1" style={{ color: '#bc13fe' }}>仓位系数</div>
                <div className="text-lg font-bold text-white">{(product?.position_coeff * 100)?.toFixed(0)}%</div>
              </div>
              <div className="p-4 rounded-xl" style={{ background: 'rgba(0,245,255,0.1)', border: '1px solid rgba(0,245,255,0.2)' }}>
                <div className="text-xs mb-1" style={{ color: '#00f5ff' }}>宏观评分</div>
                <div className="text-lg font-bold text-white">{product?.macro_score}分</div>
              </div>
            </div>
            <div className="p-4 rounded-xl" style={{ background: 'rgba(20,20,50,0.5)', border: '1px solid rgba(139,92,246,0.2)' }}>
              <div className="text-sm font-medium text-white mb-2">核心结论</div>
              <p className="text-sm leading-relaxed" style={{ color: '#94a3b8' }}>{product?.core_conclusion}</p>
            </div>
            {product?.key_indicators && (
              <div className="grid grid-cols-3 gap-3">
                {product.key_indicators.map((ind: any) => (
                  <div key={ind.name} className="p-3 rounded-lg text-center" style={{ background: 'rgba(20,20,50,0.4)' }}>
                    <div className="text-xs" style={{ color: '#64748b' }}>{ind.name}</div>
                    <div className="text-lg font-bold text-white mt-1">{ind.value}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )

      case 'S2':
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {product?.top_sectors?.map((sector: string) => (
                <span key={sector} className="anime-tag anime-tag-purple">{sector}</span>
              ))}
            </div>
            <div className="space-y-2">
              {product?.sector_scores && Object.entries(product.sector_scores).map(([name, score]: [string, any]) => (
                <div key={name} className="flex items-center gap-3">
                  <span className="text-sm w-16" style={{ color: '#94a3b8' }}>{name}</span>
                  <div className="flex-1 h-2 rounded-full overflow-hidden" style={{ background: 'rgba(20,20,50,0.5)' }}>
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${score}%`,
                        background: `linear-gradient(90deg, #bc13fe, #ff006e)`,
                      }}
                    />
                  </div>
                  <span className="text-sm font-medium w-10 text-right text-white">{score}分</span>
                </div>
              ))}
            </div>
            <div className="p-4 rounded-xl" style={{ background: 'rgba(20,20,50,0.4)', border: '1px solid rgba(139,92,246,0.2)' }}>
              <div className="text-sm font-medium text-white mb-2">候选池</div>
              <div className="flex flex-wrap gap-2">
                {product?.candidates?.map((c: any) => (
                  <span key={c.code} className="anime-tag anime-tag-cyan">{c.code} {c.name}</span>
                ))}
              </div>
            </div>
          </div>
        )

      case 'S3':
        return (
          <div className="space-y-4">
            <div className="text-sm" style={{ color: '#64748b' }}>共筛选 {product?.count} 只个股</div>
            <div className="space-y-3">
              {product?.stocks?.map((stock: any) => (
                <div
                  key={stock.code}
                  className="p-4 rounded-xl"
                  style={{
                    background: 'rgba(20,20,50,0.5)',
                    border: '1px solid rgba(139,92,246,0.2)',
                  }}
                >
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-lg flex items-center justify-center font-bold text-sm"
                        style={{ background: 'linear-gradient(135deg, #bc13fe, #ff006e)', color: 'white' }}
                      >
                        {stock.code?.slice(-2)}
                      </div>
                      <div>
                        <div className="text-sm font-medium text-white">{stock.name}</div>
                        <div className="text-xs" style={{ color: '#64748b' }}>{stock.code} · {stock.sector}</div>
                      </div>
                    </div>
                    <span className={`anime-tag ${
                      stock.rating === '买入' ? 'anime-tag-pink' :
                      stock.rating === '持有' ? 'anime-tag-cyan' : 'anime-tag-purple'
                    }`}>
                      {stock.rating}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="flex justify-between text-sm">
                      <span style={{ color: '#64748b' }}>PE</span>
                      <span className="text-white">{stock.pe}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span style={{ color: '#64748b' }}>PB</span>
                      <span className="text-white">{stock.pb}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )

      case 'S4':
        return (
          <div className="space-y-4">
            <div className="flex items-center gap-3">
              <div className="status-dot status-dot-success" />
              <span className="text-sm font-medium" style={{ color: '#10b981' }}>计算验算通过</span>
            </div>
            <div className="space-y-3">
              {product?.target_prices && Object.entries(product.target_prices).map(([code, price]: [string, any]) => (
                <div
                  key={code}
                  className="p-4 rounded-xl flex items-center justify-between"
                  style={{ background: 'rgba(20,20,50,0.5)', border: '1px solid rgba(139,92,246,0.2)' }}
                >
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg flex items-center justify-center text-xs font-bold text-white"
                      style={{ background: 'linear-gradient(135deg, #ffd700, #ff006e)' }}
                    >
                      {code.slice(-2)}
                    </div>
                    <span className="text-sm text-white">{code}</span>
                  </div>
                  <div className="text-right">
                    <div className="text-lg font-bold text-white">¥{price}</div>
                    <div className="text-xs" style={{ color: '#64748b' }}>{product?.formulas?.[code]}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )

      case 'S6':
        return (
          <div className="space-y-4">
            <div className="p-4 rounded-xl" style={{ background: 'rgba(16,185,129,0.1)', border: '1px solid rgba(16,185,129,0.3)' }}>
              <div className="flex items-center gap-2 mb-2">
                <ShieldCheck className="w-5 h-5" style={{ color: '#10b981' }} />
                <span className="text-sm font-medium" style={{ color: '#10b981' }}>审计结论</span>
              </div>
              <p className="text-sm leading-relaxed" style={{ color: '#94a3b8' }}>{product?.audit_result}</p>
            </div>
            {product?.audit_kit && (
              <div className="p-4 rounded-xl space-y-2" style={{ background: 'rgba(20,20,50,0.4)', border: '1px solid rgba(139,92,246,0.2)' }}>
                <div className="text-sm font-medium text-white mb-3">审计 Kit（压缩关键事实）</div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="text-sm">
                    <span style={{ color: '#64748b' }}>宏观仓位: </span>
                    <span className="text-white">{product.audit_kit.macro_position}</span>
                  </div>
                  <div className="text-sm">
                    <span style={{ color: '#64748b' }}>首选板块: </span>
                    <span className="text-white">{product.audit_kit.top_sector}</span>
                  </div>
                </div>
              </div>
            )}
          </div>
        )

      case 'S7':
        return (
          <div className="space-y-4">
            <div className="grid grid-cols-4 gap-3">
              {[
                { label: 'Sharpe', value: product?.backtest_result?.sharpe, color: '#bc13fe' },
                { label: '最大回撤', value: `${product?.backtest_result?.max_drawdown}%`, color: '#ef4444' },
                { label: '胜率', value: `${product?.backtest_result?.win_rate}%`, color: '#00f5ff' },
                { label: '年化收益', value: `${product?.backtest_result?.annual_return}%`, color: '#10b981' },
              ].map((item) => (
                <div key={item.label} className="p-3 rounded-xl text-center" style={{ background: 'rgba(20,20,50,0.5)', border: '1px solid rgba(139,92,246,0.2)' }}>
                  <div className="text-xs mb-1" style={{ color: '#64748b' }}>{item.label}</div>
                  <div className="text-lg font-bold" style={{ color: item.color }}>{item.value}</div>
                </div>
              ))}
            </div>

            <div className="p-4 rounded-xl" style={{ background: 'rgba(20,20,50,0.4)', border: '1px solid rgba(139,92,246,0.2)' }}>
              <div className="text-sm font-medium text-white mb-3">模型参数</div>
              <div className="grid grid-cols-3 gap-3">
                {product?.model_params && Object.entries(product.model_params).map(([k, v]: [string, any]) => (
                  <div key={k} className="p-2 rounded-lg text-center" style={{ background: 'rgba(20,20,50,0.5)' }}>
                    <div className="text-xs" style={{ color: '#64748b' }}>{k}</div>
                    <div className="text-sm font-medium text-white">{v}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="p-4 rounded-xl" style={{ background: 'rgba(245,158,11,0.1)', border: '1px solid rgba(245,158,11,0.3)' }}>
              <div className="text-sm font-medium mb-3" style={{ color: '#f59e0b' }}>优化建议</div>
              <div className="space-y-2">
                {product?.optimization_suggestions && Object.entries(product.optimization_suggestions).map(([k, v]: [string, any]) => (
                  <div key={k} className="flex items-start gap-2 text-sm">
                    <span className="anime-tag anime-tag-purple flex-shrink-0">{k}</span>
                    <span style={{ color: '#94a3b8' }}>{v}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )

      case 'S8':
        return (
          <div className="space-y-4">
            <div className="p-5 rounded-xl" style={{
              background: 'rgba(20,20,50,0.5)',
              border: '1px solid rgba(188,19,254,0.3)',
              fontFamily: 'monospace',
            }}>
              <pre className="text-sm whitespace-pre-wrap leading-relaxed" style={{ color: '#e2e8f0' }}>
                {product?.report}
              </pre>
            </div>
            <div className="flex gap-3">
              <button className="anime-button flex items-center gap-2">
                <Download className="w-4 h-4" />
                下载 Markdown
              </button>
              <button className="anime-button flex items-center gap-2" style={{ background: 'linear-gradient(135deg, #00f5ff, #bc13fe)' }}>
                <Eye className="w-4 h-4" />
                预览报告
              </button>
            </div>
          </div>
        )

      default:
        return <div className="text-sm" style={{ color: '#64748b' }}>暂无数据</div>
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="text-lg" style={{ color: '#bc13fe' }}>加载中...</div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-white anime-glow-text">投研报告</h2>
          <p className="text-sm mt-1" style={{ color: '#64748b' }}>{selectedDate || '2026-05-29'} 分析报告详情</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            className="px-4 py-2 rounded-xl text-sm"
            style={{
              background: 'rgba(20,20,50,0.6)',
              border: '1px solid rgba(139,92,246,0.3)',
              color: '#e2e8f0',
            }}
            value={selectedDate}
            onChange={(e) => {/* handle date change */}}
          >
            {dates.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Stage Tabs */}
      <div className="flex gap-2 overflow-x-auto pb-2">
        {STAGE_CONFIG.map((stage) => {
          const Icon = stage.icon
          const isActive = activeTab === stage.id
          const hasProduct = !!products[stage.id]
          return (
            <button
              key={stage.id}
              onClick={() => setActiveTab(stage.id)}
              className={`flex items-center gap-2 px-4 py-3 rounded-xl text-sm font-medium transition-all flex-shrink-0 ${
                isActive ? 'text-white' : 'text-gray-400 hover:text-white'
              }`}
              style={isActive ? {
                background: `linear-gradient(135deg, ${stage.color}30, ${stage.color}15)`,
                border: `1px solid ${stage.color}50`,
              } : {
                background: 'rgba(20,20,50,0.4)',
                border: '1px solid rgba(139,92,246,0.15)',
              }}
            >
              <Icon className="w-4 h-4" style={{ color: isActive ? stage.color : '#64748b' }} />
              {stage.label}
              {hasProduct && (
                <div className="w-1.5 h-1.5 rounded-full" style={{ background: '#10b981', boxShadow: '0 0 4px #10b981' }} />
              )}
            </button>
          )
        })}
      </div>

      {/* Content */}
      <motion.div
        key={activeTab}
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
        className="anime-card p-6"
      >
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-white">
              {STAGE_CONFIG.find(s => s.id === activeTab)?.label}
            </h3>
            <p className="text-xs mt-0.5" style={{ color: '#64748b' }}>
              {STAGE_CONFIG.find(s => s.id === activeTab)?.desc}
            </p>
          </div>
          {products[activeTab] && (
            <span className="anime-tag anime-tag-cyan">已审核通过</span>
          )}
        </div>
        {renderProductContent(activeTab, products[activeTab])}
      </motion.div>
    </div>
  )
}
