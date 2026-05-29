import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BarChart3, Calendar, Clock, Coins, FileText,
  TrendingUp, Activity, Zap, ChevronRight, Loader2,
  Play, RotateCcw
} from 'lucide-react';
import { api, type PipelineSummary } from '../api/client';

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, { text: string; cls: string }> = {
    running: { text: '运行中', cls: 'status-running' },
    completed: { text: '已完成', cls: 'status-completed' },
    waiting_intervention: { text: '等待介入', cls: 'status-waiting' },
    aborted: { text: '已中止', cls: 'status-failed' },
  };
  const s = map[status] || { text: status, cls: 'text-text-muted' };
  return <span className={`tag ${s.cls}`}>{s.text}</span>;
}

function StageBadge({ stage }: { stage: string }) {
  const colors: Record<string, string> = {
    S1: 'text-neon-pink',
    S2: 'text-neon-purple',
    S3: 'text-neon-blue',
    S4: 'text-neon-cyan',
    S5: 'text-neon-yellow',
    S6: 'text-neon-green',
    S7: 'text-neon-pink',
    S8: 'text-neon-purple',
  };
  return <span className={`font-mono text-xs font-bold ${colors[stage] || 'text-text-muted'}`}>{stage}</span>;
}

export default function Dashboard() {
  const [pipelines, setPipelines] = useState<PipelineSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [triggering, setTriggering] = useState(false);

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.listPipelines();
      setPipelines(data);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const interval = setInterval(load, 10000);
    return () => clearInterval(interval);
  }, []);

  const today = new Date().toISOString().split('T')[0];
  const todayReports = pipelines.filter(p => p.date === today);
  const latest = pipelines[0];

  const triggerNew = async () => {
    setTriggering(true);
    try {
      await api.triggerPipeline(today);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setTriggering(false);
    }
  };

  return (
    <div className="space-y-8">
      {/* 头部统计 */}
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-3xl font-bold text-white mb-2">Dashboard</h1>
          <p className="text-text-secondary">StockAI v5.1 智能分析流水线</p>
        </div>
        <button
          onClick={triggerNew}
          disabled={triggering}
          className="btn-primary flex items-center gap-2 disabled:opacity-50"
        >
          {triggering ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
          启动新分析
        </button>
      </div>

      {/* 概览卡片 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="metric-card">
          <div className="flex items-center justify-between mb-2">
            <FileText className="w-5 h-5 text-neon-purple" />
            <span className="text-xs text-text-muted">总报告数</span>
          </div>
          <div className="metric-value">{pipelines.length}</div>
        </div>
        <div className="metric-card">
          <div className="flex items-center justify-between mb-2">
            <Activity className="w-5 h-5 text-neon-blue" />
            <span className="text-xs text-text-muted">今日报告</span>
          </div>
          <div className="metric-value">{todayReports.length}</div>
        </div>
        <div className="metric-card">
          <div className="flex items-center justify-between mb-2">
            <Zap className="w-5 h-5 text-neon-yellow" />
            <span className="text-xs text-text-muted">总 Token</span>
          </div>
          <div className="metric-value">
            {pipelines.reduce((s, p) => s + (p.total_tokens || 0), 0).toLocaleString()}
          </div>
        </div>
        <div className="metric-card">
          <div className="flex items-center justify-between mb-2">
            <Coins className="w-5 h-5 text-neon-green" />
            <span className="text-xs text-text-muted">总成本</span>
          </div>
          <div className="metric-value">
            RMB {pipelines.reduce((s, p) => s + (p.total_cost || 0), 0).toFixed(2)}
          </div>
        </div>
      </div>

      {/* 今日报告 */}
      <section>
        <div className="section-title">
          <Calendar className="w-5 h-5 text-neon-purple" />
          今日报告
        </div>
        {todayReports.length === 0 ? (
          <div className="glass-card p-8 text-center">
            <BarChart3 className="w-12 h-12 text-text-muted mx-auto mb-4 opacity-50" />
            <p className="text-text-secondary">今日暂无报告</p>
            <button onClick={triggerNew} className="btn-primary mt-4">
              <Play className="w-4 h-4 inline mr-1" />
              启动分析
            </button>
          </div>
        ) : (
          <div className="grid gap-4">
            {todayReports.map(p => (
              <Link
                key={p.pipeline_id}
                to={`/report/${p.pipeline_id}`}
                className="glass-card p-5 flex items-center justify-between group"
              >
                <div className="flex items-center gap-4">
                  <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-purple-500/20 to-blue-500/20 flex items-center justify-center border border-purple-500/20">
                    <TrendingUp className="w-5 h-5 text-neon-purple" />
                  </div>
                  <div>
                    <div className="font-semibold text-white">{p.date}</div>
                    <div className="text-sm text-text-muted font-mono">{p.pipeline_id}</div>
                  </div>
                </div>
                <div className="flex items-center gap-4">
                  <StatusBadge status={p.status} />
                  <StageBadge stage={p.current_stage} />
                  <div className="text-right text-sm">
                    <div className="text-text-secondary">{p.total_tokens?.toLocaleString()} tokens</div>
                    <div className="text-text-muted">RMB {p.total_cost?.toFixed(2)}</div>
                  </div>
                  <ChevronRight className="w-5 h-5 text-text-muted group-hover:text-neon-purple transition-colors" />
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>

      {/* 历史报告 */}
      <section>
        <div className="flex items-center justify-between mb-4">
          <div className="section-title mb-0">
            <Clock className="w-5 h-5 text-neon-blue" />
            历史报告
          </div>
          <button onClick={load} className="btn-secondary flex items-center gap-1 text-xs">
            <RotateCcw className="w-3 h-3" />
            刷新
          </button>
        </div>

        {loading && pipelines.length === 0 ? (
          <div className="glass-card p-8 text-center">
            <Loader2 className="w-8 h-8 text-neon-purple animate-spin mx-auto" />
          </div>
        ) : error ? (
          <div className="glass-card p-8 text-center text-neon-red">
            {error}
          </div>
        ) : (
          <div className="glass-card overflow-hidden">
            <table className="table-glass">
              <thead>
                <tr>
                  <th>日期</th>
                  <th>Pipeline ID</th>
                  <th>状态</th>
                  <th>当前 Stage</th>
                  <th>Tokens</th>
                  <th>成本</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {pipelines.map(p => (
                  <tr key={p.pipeline_id} className="group cursor-pointer">
                    <td>{p.date}</td>
                    <td className="font-mono text-xs">{p.pipeline_id}</td>
                    <td><StatusBadge status={p.status} /></td>
                    <td><StageBadge stage={p.current_stage} /></td>
                    <td>{p.total_tokens?.toLocaleString()}</td>
                    <td>RMB {p.total_cost?.toFixed(2)}</td>
                    <td>
                      <Link to={`/report/${p.pipeline_id}`} className="text-neon-purple hover:text-white transition-colors">
                        <ChevronRight className="w-4 h-4" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
