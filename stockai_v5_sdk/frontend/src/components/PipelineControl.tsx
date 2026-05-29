import { useState } from 'react'
import { motion } from 'framer-motion'
import { Play, Pause, RotateCcw, Zap, Terminal } from 'lucide-react'

export default function PipelineControl() {
  const [isRunning, setIsRunning] = useState(false)
  const [logs, setLogs] = useState<string[]>([])

  const runPipeline = async () => {
    setIsRunning(true)
    setLogs(['[系统] 启动 StockAI 流水线...'])

    try {
      const res = await fetch('/api/v1/pipeline/run', { method: 'POST' })
      if (res.ok) {
        const data = await res.json()
        setLogs(prev => [...prev, `[成功] 流水线完成: ${data.pipeline_id}`])
      } else {
        setLogs(prev => [...prev, `[错误] 启动失败: ${res.status}`])
      }
    } catch (e) {
      setLogs(prev => [...prev, `[错误] 连接失败: ${e}`])
    }

    setIsRunning(false)
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white anime-glow-text">流水线控制</h2>
        <p className="text-sm mt-1" style={{ color: '#64748b' }}>手动触发 AI 投研分析流水线</p>
      </div>

      <div className="anime-card p-6">
        <div className="flex items-center gap-4">
          <button
            onClick={runPipeline}
            disabled={isRunning}
            className="anime-button flex items-center gap-2 disabled:opacity-50"
          >
            {isRunning ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
            {isRunning ? '运行中...' : '启动分析'}
          </button>
          <button
            onClick={() => setLogs([])}
            className="flex items-center gap-2 px-4 py-2 rounded-xl text-sm"
            style={{ background: 'rgba(20,20,50,0.6)', border: '1px solid rgba(139,92,246,0.3)', color: '#e2e8f0' }}
          >
            <RotateCcw className="w-4 h-4" />
            清空日志
          </button>
        </div>
      </div>

      <div className="anime-card p-6">
        <div className="flex items-center gap-2 mb-4">
          <Terminal className="w-5 h-5" style={{ color: '#bc13fe' }} />
          <h3 className="text-sm font-medium text-white">执行日志</h3>
        </div>
        <div
          className="p-4 rounded-xl font-mono text-sm space-y-1 max-h-[400px] overflow-y-auto"
          style={{ background: 'rgba(10,10,26,0.8)', border: '1px solid rgba(139,92,246,0.2)' }}
        >
          {logs.length === 0 ? (
            <div style={{ color: '#64748b' }}>等待启动...</div>
          ) : (
            logs.map((log, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                className="text-xs"
                style={{ color: log.includes('错误') ? '#ef4444' : log.includes('成功') ? '#10b981' : '#94a3b8' }}
              >
                {log}
              </motion.div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
