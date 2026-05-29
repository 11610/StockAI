import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import {
  Play, Pause, RotateCcw, Settings, Calendar,
  Zap, CheckCircle, Clock, AlertTriangle
} from 'lucide-react'

interface PipelineStatus {
  pipeline_id: string
  date: string
  status: string
  current_stage: string
  current_phase: string
  progress: number
  total_cost: number
  total_tokens: number
}

export default function PipelineControl() {
  const [status, setStatus] = useState<PipelineStatus | null>(null)
  const [date, setDate] = useState(new Date().toISOString().split('T')[0])
  const [config, setConfig] = useState({ yolo_mode: false, start_stage: '' })
  const [logs, setLogs] = useState<string[]>([])
  const [isRunning, setIsRunning] = useState(false)

  useEffect(() => {
    pollStatus()
    const interval = setInterval(pollStatus, 3000)
    return () => clearInterval(interval)
  }, [])

  const pollStatus = async () => {
    try {
      const res = await fetch('/api/v1/pipeline/latest')
      if (res.ok) {
        const data = await res.json()
        setStatus(data)
        setIsRunning(data.status === 'running')
      }
    } catch {
      // No active pipeline
    }
  }

  const startPipeline = async () => {
    setIsRunning(true)
    setLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] 启动流水线: ${date}`])
    try {
      const res = await fetch('/api/v1/pipeline', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ date, config }),
      })
      if (res.ok) {
        const data = await res.json()
        setLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] 流水线已创建: ${data.pipeline_id}`])
      }
    } catch (err) {
      setLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] 错误: ${err}`])
      setIsRunning(false)
    }
  }

  const getStageProgress = () => {
    const stages = ['init', 'S1', 'S2', 'S3', 'S4', 'S6', 'S7', 'S5', 'S8', 'done']
    const current = status?.current_stage || 'init'
    const idx = stages.indexOf(current)
    return Math.max(0, ((idx + 1) / stages.length) * 100)
  }

  const getStatusIcon = () => {
    switch (status?.status) {
      case 'completed': return <CheckCircle className="w-5 h-5" style={{ color: '#10b981' }} />
      case 'running': return <Zap className="w-5 h-5" style={{ color: '#ffd700' }} />
      case 'waiting_intervention': return <AlertTriangle className="w-5 h-5" style={{ color: '#f59e0b' }} />
      default: return <Clock className="w-5 h-5" style={{ color: '#64748b' }} />
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white anime-glow-text">流水线控制</h2>
        <p className="text-sm mt-1" style={{ color: '#64748b' }}>启动和管理 AI 投研分析流水线</p>
      </div>

      {/* Control Panel */}
      <div className="anime-card p-6">
        <div className="grid grid-cols-3 gap-4 mb-6">
          <div>
            <label className="text-xs font-medium mb-2 block" style={{ color: '#94a3b8' }}>分析日期</label>
            <div className="flex items-center gap-2">
              <Calendar className="w-4 h-4" style={{ color: '#64748b' }} />
              <input
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="px-3 py-2 rounded-lg text-sm w-full"
                style={{
                  background: 'rgba(20,20,50,0.6)',
                  border: '1px solid rgba(139,92,246,0.3)',
                  color: '#e2e8f0',
                }}
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-medium mb-2 block" style={{ color: '#94a3b8' }}>起始 Stage</label>
            <select
              value={config.start_stage}
              onChange={(e) => setConfig(prev => ({ ...prev, start_stage: e.target.value }))}
              className="px-3 py-2 rounded-lg text-sm w-full"
              style={{
                background: 'rgba(20,20,50,0.6)',
                border: '1px solid rgba(139,92,246,0.3)',
                color: '#e2e8f0',
              }}
            >
              <option value="">从头开始</option>
              <option value="S1">S1 宏观分析</option>
              <option value="S2">S2 板块分析</option>
              <option value="S3">S3 个股筛选</option>
              <option value="S4">S4 计算验算</option>
              <option value="S7">S7 回测验证</option>
            </select>
          </div>

          <div className="flex items-end">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={config.yolo_mode}
                onChange={(e) => setConfig(prev => ({ ...prev, yolo_mode: e.target.checked }))}
                className="w-4 h-4 rounded"
                style={{ accentColor: '#ff006e' }}
              />
              <span className="text-sm" style={{ color: '#94a3b8' }}>YOLO 模式（跳过校验）</span>
            </label>
          </div>
        </div>

        <div className="flex gap-3">
          <button
            onClick={startPipeline}
            disabled={isRunning}
            className="anime-button flex items-center gap-2"
            style={{ opacity: isRunning ? 0.6 : 1 }}
          >
            <Play className="w-4 h-4" />
            {isRunning ? '运行中...' : '启动流水线'}
          </button>

          <button
            className="px-4 py-2 rounded-xl text-sm font-medium flex items-center gap-2 transition-all"
            style={{
              background: 'rgba(20,20,50,0.6)',
              border: '1px solid rgba(139,92,246,0.3)',
              color: '#e2e8f0',
            }}
          >
            <RotateCcw className="w-4 h-4" />
            恢复断点
          </button>
        </div>
      </div>

      {/* Status Panel */}
      {status && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="anime-card p-6"
        >
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              {getStatusIcon()}
              <div>
                <div className="text-sm font-medium text-white">流水线状态</div>
                <div className="text-xs" style={{ color: '#64748b' }}>{status.pipeline_id}</div>
              </div>
            </div>
            <div className="flex gap-2">
              <span className="anime-tag anime-tag-cyan">{status.current_stage}</span>
              <span className="anime-tag anime-tag-purple">{status.current_phase}</span>
            </div>
          </div>

          <div className="mb-4">
            <div className="flex justify-between text-xs mb-1">
              <span style={{ color: '#64748b' }}>进度</span>
              <span className="text-white">{getStageProgress().toFixed(0)}%</span>
            </div>
            <div className="h-2 rounded-full overflow-hidden" style={{ background: 'rgba(20,20,50,0.5)' }}>
              <motion.div
                className="h-full rounded-full"
                style={{ background: 'linear-gradient(90deg, #bc13fe, #ff006e)' }}
                initial={{ width: 0 }}
                animate={{ width: `${getStageProgress()}%` }}
                transition={{ duration: 0.5 }}
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-4">
            <div className="p-3 rounded-lg text-center" style={{ background: 'rgba(20,20,50,0.4)' }}>
              <div className="text-xs" style={{ color: '#64748b' }}>总成本</div>
              <div className="text-lg font-bold text-white">¥{status.total_cost?.toFixed(2) || '0.00'}</div>
            </div>
            <div className="p-3 rounded-lg text-center" style={{ background: 'rgba(20,20,50,0.4)' }}>
              <div className="text-xs" style={{ color: '#64748b' }}>Token 消耗</div>
              <div className="text-lg font-bold text-white">{status.total_tokens?.toLocaleString() || 0}</div>
            </div>
            <div className="p-3 rounded-lg text-center" style={{ background: 'rgba(20,20,50,0.4)' }}>
              <div className="text-xs" style={{ color: '#64748b' }}>日期</div>
              <div className="text-lg font-bold text-white">{status.date}</div>
            </div>
          </div>
        </motion.div>
      )}

      {/* Logs */}
      <div className="anime-card p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-medium text-white">运行日志</h3>
          <button
            onClick={() => setLogs([])}
            className="text-xs px-2 py-1 rounded-lg"
            style={{ color: '#64748b', background: 'rgba(20,20,50,0.4)' }}
          >
            清空
          </button>
        </div>
        <div className="space-y-1 max-h-[300px] overflow-y-auto font-mono text-xs">
          {logs.length === 0 ? (
            <div className="text-center py-8" style={{ color: '#64748b' }}>暂无日志...</div>
          ) : (
            logs.map((log, i) => (
              <div key={i} className="py-1" style={{ color: '#94a3b8' }}>
                {log}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
