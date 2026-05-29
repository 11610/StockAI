import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { TrendingUp, Shield, Brain, Zap, Calendar, ChevronRight, FileText } from 'lucide-react'
import type { ViewType } from '../App'

interface DashboardProps {
  onDateSelect: (date: string) => void
  onViewChange: (view: ViewType) => void
}

interface PipelineSummary {
  pipeline_id: string
  date: string
  status: string
  current_stage: string
  total_cost: number
  completed: boolean
}

export default function Dashboard({ onDateSelect, onViewChange }: DashboardProps) {
  const [recentPipelines, setRecentPipelines] = useState<PipelineSummary[]>([])
  const [stats, setStats] = useState({
    totalRuns: 0,
    successRate: 0,
    avgCost: 0,
    totalTokens: 0,
  })

  useEffect(() => {
    fetchRecentPipelines()
    fetchStats()
  }, [])

  const fetchRecentPipelines = async () => {
    try {
      const res = await fetch('/api/v1/pipeline?limit=5')
      if (res.ok) {
        const data = await res.json()
        setRecentPipelines(data.pipelines || [])
      }
    } catch {
      // Fallback mock data
      setRecentPipelines([
        { pipeline_id: 'cli-20260529-001', date: '2026-05-29', status: 'completed', current_stage: 'done', total_cost: 2.35, completed: true },
        { pipeline_id: 'cli-20260528-001', date: '2026-05-28', status: 'completed', current_stage: 'done', total_cost: 3.12, completed: true },
      ])
    }
  }

  const fetchStats = async () => {
    try {
      const res = await fetch('/api/v1/metrics')
      if (res.ok) {
        const data = await res.json()
        setStats(data)
      }
    } catch {
      setStats({ totalRuns: 42, successRate: 93, avgCost: 2.8, totalTokens: 1280000 })
    }
  }

  const statCards = [
    { label: '总运行次数', value: stats.totalRuns, icon: Zap, color: '#ffd700' },
    { label: '成功率', value: `${stats.successRate}%`, icon: Shield, color: '#10b981' },
    { label: '平均成本', value: `¥${stats.avgCost}`, icon: TrendingUp, color: '#00f5ff' },
    { label: '总 Token 消耗', value: `${(stats.totalTokens / 10000).toFixed(1)}万`, icon: Brain, color: '#bc13fe' },
  ]

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-white anime-glow-text">投研总览</h2>
          <p className="text-sm mt-1" style={{ color: '#64748b' }}>实时监控 AI 投研流水线运行状态</p>
        </div>
        <button
          onClick={() => onViewChange('pipeline')}
          className="anime-button flex items-center gap-2"
        >
          <Zap className="w-4 h-4" />
          启动新分析
        </button>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-4 gap-4">
        {statCards.map((card, i) => {
          const Icon = card.icon
          return (
            <motion.div
              key={card.label}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.1 }}
              className="anime-card p-5"
            >
              <div className="flex items-center justify-between mb-3">
                <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: `${card.color}15` }}>
                  <Icon className="w-5 h-5" style={{ color: card.color }} />
                </div>
                <span className="anime-tag anime-tag-cyan">今日</span>
              </div>
              <div className="text-2xl font-bold text-white">{card.value}</div>
              <div className="text-xs mt-1" style={{ color: '#64748b' }}>{card.label}</div>
            </motion.div>
          )
        })}
      </div>

      {/* Stage Pipeline Visualization */}
      <div className="anime-card p-6">
        <h3 className="text-lg font-semibold text-white mb-4 flex items-center gap-2">
          <TrendingUp className="w-5 h-5" style={{ color: '#bc13fe' }} />
          分析流水线 Stage 流程
        </h3>
        <div className="flex items-center gap-2 overflow-x-auto py-2">
          {['S1 宏观', 'S2 板块', 'S3 个股', 'S4 计算', 'S6 审计', 'S7 回测', 'S5 总审', 'S8 报告'].map((stage, i) => (
            <div key={stage} className="flex items-center gap-2 flex-shrink-0">
              <div
                className="px-4 py-2 rounded-lg text-sm font-medium"
                style={{
                  background: i < 6 ? 'linear-gradient(135deg, rgba(188,19,254,0.3), rgba(255,0,110,0.2))' : 'rgba(20,20,50,0.5)',
                  border: i < 6 ? '1px solid rgba(188,19,254,0.4)' : '1px solid rgba(139,92,246,0.2)',
                  color: i < 6 ? '#e2e8f0' : '#64748b',
                }}
              >
                {stage}
              </div>
              {i < 7 && (
                <ChevronRight className="w-4 h-4 flex-shrink-0" style={{ color: '#64748b' }} />
              )}
            </div>
          ))}
        </div>
        <div className="mt-3 flex gap-4 text-xs" style={{ color: '#64748b' }}>
          <span className="flex items-center gap-1"><div className="w-2 h-2 rounded-full" style={{ background: '#bc13fe' }} />已完成</span>
          <span className="flex items-center gap-1"><div className="w-2 h-2 rounded-full" style={{ background: '#f59e0b' }} />进行中</span>
          <span className="flex items-center gap-1"><div className="w-2 h-2 rounded-full" style={{ background: '#64748b' }} />待执行</span>
        </div>
      </div>

      {/* Recent Reports */}
      <div className="anime-card p-6">
        <h3 className="text-lg font-semibold text-white mb-4 flex items-center gap-2">
          <Calendar className="w-5 h-5" style={{ color: '#00f5ff' }} />
          近期报告
        </h3>
        <div className="space-y-3">
          {recentPipelines.length === 0 ? (
            <div className="text-center py-8" style={{ color: '#64748b' }}>暂无报告，点击上方按钮启动新分析</div>
          ) : (
            recentPipelines.map((pipeline) => (
              <div
                key={pipeline.pipeline_id}
                className="flex items-center justify-between p-4 rounded-xl cursor-pointer transition-all"
                style={{
                  background: 'rgba(20, 20, 50, 0.4)',
                  border: '1px solid rgba(139, 92, 246, 0.15)',
                }}
                onClick={() => {
                  onDateSelect(pipeline.date)
                  onViewChange('reports')
                }}
              >
                <div className="flex items-center gap-4">
                  <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: 'rgba(0, 245, 255, 0.1)' }}>
                    <FileText className="w-5 h-5" style={{ color: '#00f5ff' }} />
                  </div>
                  <div>
                    <div className="text-sm font-medium text-white">{pipeline.date} 投研报告</div>
                    <div className="text-xs mt-0.5" style={{ color: '#64748b' }}>ID: {pipeline.pipeline_id}</div>
                  </div>
                </div>
                <div className="flex items-center gap-4">
                  <span className={`anime-tag ${pipeline.completed ? 'anime-tag-cyan' : 'anime-tag-pink'}`}>
                    {pipeline.completed ? '已完成' : pipeline.current_stage}
                  </span>
                  <span className="text-xs" style={{ color: '#64748b' }}>¥{pipeline.total_cost?.toFixed(2) || '0.00'}</span>
                  <ChevronRight className="w-4 h-4" style={{ color: '#64748b' }} />
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
