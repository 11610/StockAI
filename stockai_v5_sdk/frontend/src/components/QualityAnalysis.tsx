import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import {
  Activity, Cpu, MessageSquare, AlertTriangle, CheckCircle,
  XCircle, Clock, BarChart2, Zap, BrainCircuit, Shield, ChevronRight
} from 'lucide-react'

interface ExecutionLogEntry {
  stage: string
  action: string
  timestamp: string
  [key: string]: any
}

interface QualityMetrics {
  pipeline_id: string
  total_tokens: number
  total_cost: number
  execution_time_ms: number
  tool_calls: number
  validation_passes: number
  validation_fails: number
  audit_passes: number
  audit_fails: number
  retry_count: number
  stage_breakdown: Record<string, {
    tokens: number
    duration_ms: number
    tool_calls: number
  }>
}

export default function QualityAnalysis() {
  const [logs, setLogs] = useState<ExecutionLogEntry[]>([])
  const [metrics, setMetrics] = useState<QualityMetrics | null>(null)
  const [activeTab, setActiveTab] = useState<'overview' | 'logs' | 'tools'>('overview')

  useEffect(() => {
    loadQualityData()
  }, [])

  const loadQualityData = async () => {
    try {
      // Try fetching from API
      const res = await fetch('/api/v1/pipeline/latest/state')
      if (res.ok) {
        const data = await res.json()
        setLogs(data.execution_log || [])
        setMetrics({
          pipeline_id: data.pipeline_id,
          total_tokens: data.total_tokens,
          total_cost: data.total_cost,
          execution_time_ms: 0,
          tool_calls: data.execution_log?.filter((l: any) => l.action === 'tool_call').length || 0,
          validation_passes: data.gate_results?.filter((r: any) => r.status === 'pass').length || 0,
          validation_fails: data.gate_results?.filter((r: any) => r.status === 'fail').length || 0,
          audit_passes: data.execution_log?.filter((l: any) => l.action === 'audit' && l.status === 'pass').length || 0,
          audit_fails: data.execution_log?.filter((l: any) => l.action === 'audit' && l.status === 'fail').length || 0,
          retry_count: Object.values(data.retry_counts || {}).reduce((a: number, b: any) => a + b, 0),
          stage_breakdown: {},
        })
      }
    } catch {
      setLogs(getMockLogs())
      setMetrics(getMockMetrics())
    }
  }

  const getMockLogs = (): ExecutionLogEntry[] => [
    { stage: 'init', action: 'advance', timestamp: '2026-05-29T09:00:00Z', to: 'S1' },
    { stage: 'S1', action: 'execute_start', timestamp: '2026-05-29T09:00:01Z', has_feedback: false },
    { stage: 'S1', action: 'tool_call', timestamp: '2026-05-29T09:00:05Z', tool: 'search_web', args: '2026年5月宏观经济数据' },
    { stage: 'S1', action: 'tool_call', timestamp: '2026-05-29T09:00:08Z', tool: 'search_web', args: 'PMI PPI 最新数据' },
    { stage: 'S1', action: 'execute_complete', timestamp: '2026-05-29T09:00:12Z' },
    { stage: 'S1', action: 'validate', timestamp: '2026-05-29T09:00:13Z', status: 'pass', tier: 'L1' },
    { stage: 'S1', action: 'audit', timestamp: '2026-05-29T09:00:15Z', status: 'pass', score: 85 },
    { stage: 'S1', action: 'advance', timestamp: '2026-05-29T09:00:16Z', to: 'S2' },
    { stage: 'S2', action: 'execute_start', timestamp: '2026-05-29T09:00:17Z' },
    { stage: 'S2', action: 'tool_call', timestamp: '2026-05-29T09:00:20Z', tool: 'search_web', args: 'A股板块轮动 2026' },
    { stage: 'S2', action: 'execute_complete', timestamp: '2026-05-29T09:00:25Z' },
    { stage: 'S2', action: 'validate', timestamp: '2026-05-29T09:00:26Z', status: 'pass', tier: 'L1' },
    { stage: 'S2', action: 'audit', timestamp: '2026-05-29T09:00:28Z', status: 'pass', score: 78 },
    { stage: 'S2', action: 'advance', timestamp: '2026-05-29T09:00:29Z', to: 'S3' },
    { stage: 'S3', action: 'execute_start', timestamp: '2026-05-29T09:00:30Z' },
    { stage: 'S3', action: 'tool_call', timestamp: '2026-05-29T09:00:35Z', tool: 'browser_snapshot', args: '东方财富 600519' },
    { stage: 'S3', action: 'execute_complete', timestamp: '2026-05-29T09:00:45Z' },
    { stage: 'S3', action: 'validate', timestamp: '2026-05-29T09:00:46Z', status: 'pass', tier: 'L3' },
    { stage: 'S3', action: 'audit', timestamp: '2026-05-29T09:00:48Z', status: 'pass', score: 82 },
    { stage: 'S3', action: 'advance', timestamp: '2026-05-29T09:00:49Z', to: 'S4' },
    { stage: 'S4', action: 'execute_start', timestamp: '2026-05-29T09:00:50Z' },
    { stage: 'S4', action: 'validate', timestamp: '2026-05-29T09:00:55Z', status: 'pass', tier: 'L1' },
    { stage: 'S4', action: 'advance', timestamp: '2026-05-29T09:00:56Z', to: 'S6' },
    { stage: 'S6', action: 'execute_start', timestamp: '2026-05-29T09:00:57Z' },
    { stage: 'S6', action: 'validate', timestamp: '2026-05-29T09:01:00Z', status: 'pass', tier: 'L1' },
    { stage: 'S6', action: 'advance', timestamp: '2026-05-29T09:01:01Z', to: 'S7' },
    { stage: 'S7', action: 'execute_start', timestamp: '2026-05-29T09:01:02Z' },
    { stage: 'S7', action: 'validate', timestamp: '2026-05-29T09:01:10Z', status: 'pass', tier: 'L1' },
    { stage: 'S7', action: 'audit', timestamp: '2026-05-29T09:01:12Z', status: 'pass', score: 88 },
    { stage: 'S5', action: 'total_audit', timestamp: '2026-05-29T09:01:15Z', status: 'pass' },
    { stage: 'S5', action: 'advance', timestamp: '2026-05-29T09:01:16Z', to: 'S8' },
    { stage: 'S8', action: 'execute_start', timestamp: '2026-05-29T09:01:17Z' },
    { stage: 'S8', action: 'validate', timestamp: '2026-05-29T09:01:20Z', status: 'pass', tier: 'L1' },
    { stage: 'S8', action: 'advance', timestamp: '2026-05-29T09:01:21Z', to: 'done' },
  ]

  const getMockMetrics = (): QualityMetrics => ({
    pipeline_id: 'cli-20260529-001',
    total_tokens: 28500,
    total_cost: 3.42,
    execution_time_ms: 82000,
    tool_calls: 5,
    validation_passes: 8,
    validation_fails: 0,
    audit_passes: 4,
    audit_fails: 0,
    retry_count: 0,
    stage_breakdown: {
      S1: { tokens: 4200, duration_ms: 15000, tool_calls: 2 },
      S2: { tokens: 3800, duration_ms: 12000, tool_calls: 1 },
      S3: { tokens: 8500, duration_ms: 18000, tool_calls: 1 },
      S4: { tokens: 2100, duration_ms: 5000, tool_calls: 0 },
      S6: { tokens: 3200, duration_ms: 8000, tool_calls: 0 },
      S7: { tokens: 4800, duration_ms: 14000, tool_calls: 0 },
      S8: { tokens: 1900, duration_ms: 5000, tool_calls: 0 },
    },
  })

  const getActionIcon = (action: string) => {
    switch (action) {
      case 'execute_start': return <Zap className="w-4 h-4" style={{ color: '#ffd700' }} />
      case 'execute_complete': return <CheckCircle className="w-4 h-4" style={{ color: '#10b981' }} />
      case 'validate': return <Shield className="w-4 h-4" style={{ color: '#00f5ff' }} />
      case 'audit': return <BrainCircuit className="w-4 h-4" style={{ color: '#bc13fe' }} />
      case 'tool_call': return <Cpu className="w-4 h-4" style={{ color: '#f59e0b' }} />
      case 'retry': return <AlertTriangle className="w-4 h-4" style={{ color: '#f59e0b' }} />
      case 'advance': return <ChevronRight className="w-4 h-4" style={{ color: '#64748b' }} />
      case 'total_audit': return <Activity className="w-4 h-4" style={{ color: '#ff006e' }} />
      default: return <Activity className="w-4 h-4" style={{ color: '#64748b' }} />
    }
  }

  const getActionColor = (action: string, status?: string) => {
    if (status === 'fail') return '#ef4444'
    if (status === 'pass') return '#10b981'
    switch (action) {
      case 'execute_start': return '#ffd700'
      case 'execute_complete': return '#10b981'
      case 'validate': return '#00f5ff'
      case 'audit': return '#bc13fe'
      case 'tool_call': return '#f59e0b'
      case 'retry': return '#ef4444'
      case 'advance': return '#64748b'
      case 'total_audit': return '#ff006e'
      default: return '#64748b'
    }
  }

  const formatTime = (timestamp: string) => {
    const date = new Date(timestamp)
    return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  }

  if (!metrics) {
    return <div className="flex items-center justify-center h-64"><div style={{ color: '#bc13fe' }}>加载中...</div></div>
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h2 className="text-2xl font-bold text-white anime-glow-text">AI 质量分析</h2>
        <p className="text-sm mt-1" style={{ color: '#64748b' }}>分析 Agent 执行质量、工具调用效率与上下文管理</p>
      </div>

      {/* Tabs */}
      <div className="flex gap-2">
        {[
          { id: 'overview', label: '总览', icon: BarChart2 },
          { id: 'logs', label: '执行日志', icon: Activity },
          { id: 'tools', label: '工具调用', icon: Cpu },
        ].map((tab) => {
          const Icon = tab.icon
          const isActive = activeTab === tab.id
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium transition-all ${
                isActive ? 'text-white' : 'text-gray-400 hover:text-white'
              }`}
              style={isActive ? {
                background: 'linear-gradient(135deg, rgba(188,19,254,0.3), rgba(255,0,110,0.15))',
                border: '1px solid rgba(188,19,254,0.4)',
              } : { background: 'rgba(20,20,50,0.4)', border: '1px solid rgba(139,92,246,0.15)' }}
            >
              <Icon className="w-4 h-4" />
              {tab.label}
            </button>
          )
        })}
      </div>

      {activeTab === 'overview' && (
        <>
          {/* Metrics Grid */}
          <div className="grid grid-cols-4 gap-4">
            {[
              { label: '总 Token', value: metrics.total_tokens.toLocaleString(), icon: MessageSquare, color: '#bc13fe' },
              { label: '总成本', value: `¥${metrics.total_cost}`, icon: Activity, color: '#ff006e' },
              { label: '工具调用', value: metrics.tool_calls, icon: Cpu, color: '#f59e0b' },
              { label: '重试次数', value: metrics.retry_count, icon: AlertTriangle, color: '#ef4444' },
            ].map((item, i) => {
              const Icon = item.icon
              return (
                <motion.div
                  key={item.label}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: i * 0.1 }}
                  className="anime-card p-5"
                >
                  <div className="flex items-center justify-between mb-3">
                    <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: `${item.color}15` }}>
                      <Icon className="w-5 h-5" style={{ color: item.color }} />
                    </div>
                  </div>
                  <div className="text-2xl font-bold text-white">{item.value}</div>
                  <div className="text-xs mt-1" style={{ color: '#64748b' }}>{item.label}</div>
                </motion.div>
              )
            })}
          </div>

          {/* Validation & Audit Stats */}
          <div className="grid grid-cols-2 gap-4">
            <div className="anime-card p-5">
              <h3 className="text-sm font-medium text-white mb-4">校验结果分布</h3>
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm flex items-center gap-2" style={{ color: '#94a3b8' }}>
                    <CheckCircle className="w-4 h-4" style={{ color: '#10b981' }} />通过
                  </span>
                  <span className="text-sm font-medium" style={{ color: '#10b981' }}>{metrics.validation_passes}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm flex items-center gap-2" style={{ color: '#94a3b8' }}>
                    <XCircle className="w-4 h-4" style={{ color: '#ef4444' }} />失败
                  </span>
                  <span className="text-sm font-medium" style={{ color: '#ef4444' }}>{metrics.validation_fails}</span>
                </div>
              </div>
            </div>

            <div className="anime-card p-5">
              <h3 className="text-sm font-medium text-white mb-4">审核结果分布</h3>
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm flex items-center gap-2" style={{ color: '#94a3b8' }}>
                    <CheckCircle className="w-4 h-4" style={{ color: '#10b981' }} />通过
                  </span>
                  <span className="text-sm font-medium" style={{ color: '#10b981' }}>{metrics.audit_passes}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm flex items-center gap-2" style={{ color: '#94a3b8' }}>
                    <XCircle className="w-4 h-4" style={{ color: '#ef4444' }} />失败
                  </span>
                  <span className="text-sm font-medium" style={{ color: '#ef4444' }}>{metrics.audit_fails}</span>
                </div>
              </div>
            </div>
          </div>

          {/* Stage Breakdown */}
          <div className="anime-card p-6">
            <h3 className="text-sm font-medium text-white mb-4">Stage 资源消耗分析</h3>
            <div className="space-y-4">
              {Object.entries(metrics.stage_breakdown).map(([stage, data]: [string, any]) => (
                <div key={stage} className="flex items-center gap-4">
                  <div className="w-12 text-sm font-medium text-white">{stage}</div>
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <div className="flex-1 h-2 rounded-full overflow-hidden" style={{ background: 'rgba(20,20,50,0.5)' }}>
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${Math.min((data.tokens / 10000) * 100, 100)}%`,
                            background: 'linear-gradient(90deg, #bc13fe, #ff006e)',
                          }}
                        />
                      </div>
                      <span className="text-xs w-16 text-right text-white">{data.tokens.toLocaleString()} tokens</span>
                    </div>
                    <div className="flex gap-4 text-xs" style={{ color: '#64748b' }}>
                      <span>{(data.duration_ms / 1000).toFixed(1)}s</span>
                      <span>{data.tool_calls} 次工具调用</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      {activeTab === 'logs' && (
        <div className="anime-card p-6">
          <h3 className="text-sm font-medium text-white mb-4">执行日志 ({logs.length} 条)</h3>
          <div className="space-y-2 max-h-[600px] overflow-y-auto">
            {logs.map((log, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.02 }}
                className="flex items-center gap-3 p-3 rounded-lg"
                style={{
                  background: 'rgba(20,20,50,0.3)',
                  border: '1px solid rgba(139,92,246,0.1)',
                }}
              >
                <div className="w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0"
                  style={{ background: `${getActionColor(log.action, log.status)}15` }}
                >
                  {getActionIcon(log.action)}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-white">{log.stage}</span>
                    <span className="text-xs" style={{ color: getActionColor(log.action, log.status) }}>{log.action}</span>
                    {log.status && (
                      <span className={`anime-tag ${log.status === 'pass' ? 'anime-tag-cyan' : 'anime-tag-pink'}`}>
                        {log.status}
                      </span>
                    )}
                    {log.tier && (
                      <span className="anime-tag anime-tag-purple">{log.tier}</span>
                    )}
                  </div>
                  {log.tool && (
                    <div className="text-xs mt-1 truncate" style={{ color: '#64748b' }}>
                      {log.tool}: {log.args}
                    </div>
                  )}
                  {log.feedback && (
                    <div className="text-xs mt-1" style={{ color: '#f59e0b' }}>反馈: {log.feedback}</div>
                  )}
                </div>
                <div className="text-xs flex-shrink-0" style={{ color: '#64748b' }}>
                  <Clock className="w-3 h-3 inline mr-1" />
                  {formatTime(log.timestamp)}
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      )}

      {activeTab === 'tools' && (
        <div className="space-y-4">
          <div className="anime-card p-6">
            <h3 className="text-sm font-medium text-white mb-4">工具调用统计</h3>
            <div className="grid grid-cols-3 gap-4">
              {[
                { tool: 'search_web', count: 3, avg_latency: '3.2s', success: 100 },
                { tool: 'browser_snapshot', count: 1, avg_latency: '8.5s', success: 100 },
                { tool: 'calc_verify', count: 0, avg_latency: '-', success: 0 },
              ].map((t) => (
                <div key={t.tool} className="p-4 rounded-xl" style={{ background: 'rgba(20,20,50,0.4)', border: '1px solid rgba(139,92,246,0.2)' }}>
                  <div className="flex items-center gap-2 mb-3">
                    <Cpu className="w-5 h-5" style={{ color: '#f59e0b' }} />
                    <span className="text-sm font-medium text-white">{t.tool}</span>
                  </div>
                  <div className="space-y-2">
                    <div className="flex justify-between text-sm">
                      <span style={{ color: '#64748b' }}>调用次数</span>
                      <span className="text-white">{t.count}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span style={{ color: '#64748b' }}>平均延迟</span>
                      <span className="text-white">{t.avg_latency}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span style={{ color: '#64748b' }}>成功率</span>
                      <span style={{ color: '#10b981' }}>{t.success}%</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="anime-card p-6">
            <h3 className="text-sm font-medium text-white mb-4">上下文缓存分析</h3>
            <div className="grid grid-cols-2 gap-4">
              <div className="p-4 rounded-xl" style={{ background: 'rgba(20,20,50,0.4)', border: '1px solid rgba(139,92,246,0.2)' }}>
                <div className="text-xs mb-1" style={{ color: '#64748b' }}>缓存命中次数</div>
                <div className="text-2xl font-bold text-white">12</div>
                <div className="text-xs mt-1" style={{ color: '#10b981' }}>节省 34% Token</div>
              </div>
              <div className="p-4 rounded-xl" style={{ background: 'rgba(20,20,50,0.4)', border: '1px solid rgba(139,92,246,0.2)' }}>
                <div className="text-xs mb-1" style={{ color: '#64748b' }}>上下文切换次数</div>
                <div className="text-2xl font-bold text-white">2</div>
                <div className="text-xs mt-1" style={{ color: '#f59e0b' }}>S6 Fresh Context + S7 回测</div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
