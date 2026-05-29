import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  ArrowLeft, TrendingUp, BarChart3, Search, FlaskConical,
  Coins, Clock, Activity, CheckCircle, XCircle, AlertTriangle,
  Loader2
} from 'lucide-react';
import { api, type PipelineState } from '../api/client';

function StatusIcon({ status }: { status: string }) {
  if (status === 'pass' || status === 'completed') return <CheckCircle className="w-4 h-4 text-neon-green" />;
  if (status === 'fail') return <XCircle className="w-4 h-4 text-neon-red" />;
  if (status === 'degraded') return <AlertTriangle className="w-4 h-4 text-neon-yellow" />;
  return <Activity className="w-4 h-4 text-text-muted" />;
}

function SectionCard({ title, icon: Icon, children, color = 'purple' }: {
  title: string;
  icon: any;
  children: React.ReactNode;
  color?: string;
}) {
  const colorMap: Record<string, string> = {
    pink: 'from-pink-500/20 to-purple-500/20 border-pink-500/20',
    purple: 'from-purple-500/20 to-blue-500/20 border-purple-500/20',
    blue: 'from-blue-500/20 to-cyan-500/20 border-blue-500/20',
    cyan: 'from-cyan-500/20 to-green-500/20 border-cyan-500/20',
    green: 'from-green-500/20 to-yellow-500/20 border-green-500/20',
  };
  return (
    <div className="glass-card p-6">
      <div className="flex items-center gap-3 mb-4">
        <div className={`w-10 h-10 rounded-xl bg-gradient-to-br ${colorMap[color]} flex items-center justify-center border`}>
          <Icon className={`w-5 h-5 text-neon-${color === 'pink' ? 'pink' : color === 'cyan' ? 'cyan' : color === 'green' ? 'green' : 'purple'}`} />
        </div>
        <h2 className="text-lg font-semibold text-white">{title}</h2>
      </div>
      {children}
    </div>
  );
}

function KeyValueGrid({ data }: { data: Record<string, any> }) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
      {Object.entries(data).map(([k, v]) => (
        <div key={k} className="bg-white/5 rounded-lg p-3 border border-white/5">
          <div className="text-xs text-text-muted uppercase tracking-wider">{k}</div>
          <div className="text-sm text-white font-medium mt-1">
            {typeof v === 'boolean' ? (v ? '是' : '否') : String(v)}
          </div>
        </div>
      ))}
    </div>
  );
}

export default function ReportDetail() {
  const { id } = useParams();
  const [state, setState] = useState<PipelineState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!id) return;
    api.getPipeline(id)
      .then(setState)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-10 h-10 text-neon-purple animate-spin" />
      </div>
    );
  }
  if (error || !state) {
    return (
      <div className="glass-card p-8 text-center text-neon-red">
        {error || '报告不存在'}
      </div>
    );
  }

  const s1 = state.products?.S1 || {};
  const s2 = state.products?.S2 || {};
  const s3 = state.products?.S3 || {};
  const s7 = state.products?.S7 || {};

  return (
    <div className="space-y-6">
      {/* 头部 */}
      <div className="flex items-center gap-4">
        <Link to="/" className="btn-secondary p-2">
          <ArrowLeft className="w-4 h-4" />
        </Link>
        <div>
          <h1 className="text-2xl font-bold text-white">分析报告</h1>
          <p className="text-sm text-text-muted font-mono">{state.pipeline_id}</p>
        </div>
      </div>

      {/* 概览栏 */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="metric-card">
          <div className="text-xs text-text-muted">日期</div>
          <div className="text-lg font-semibold text-white mt-1">{state.date}</div>
        </div>
        <div className="metric-card">
          <div className="text-xs text-text-muted">状态</div>
          <div className="text-lg font-semibold mt-1 flex items-center gap-2">
            <StatusIcon status={state.status} />
            <span className={state.status === 'completed' ? 'text-neon-green' : state.status === 'running' ? 'text-neon-blue' : 'text-neon-yellow'}>
              {state.status}
            </span>
          </div>
        </div>
        <div className="metric-card">
          <div className="text-xs text-text-muted flex items-center gap-1"><Coins className="w-3 h-3" />成本</div>
          <div className="text-lg font-semibold text-white mt-1">RMB {state.total_cost?.toFixed(2)}</div>
        </div>
        <div className="metric-card">
          <div className="text-xs text-text-muted flex items-center gap-1"><Activity className="w-3 h-3" />Tokens</div>
          <div className="text-lg font-semibold text-white mt-1">{state.total_tokens?.toLocaleString()}</div>
        </div>
      </div>

      {/* S1 宏观分析 */}
      {s1.direction && (
        <SectionCard title="宏观分析 (S1)" icon={TrendingUp} color="pink">
          <div className="flex items-center gap-3 mb-4">
            <span className={`tag ${s1.direction === 'bull' ? 'tag-bull' : s1.direction === 'bear' ? 'tag-bear' : 'tag-neutral'}`}>
              {s1.direction === 'bull' ? '看多' : s1.direction === 'bear' ? '看空' : '中性'}
            </span>
            {s1.position_coeff !== undefined && (
              <span className="tag">
                仓位系数: {s1.position_coeff}
              </span>
            )}
            {s1.macro_score !== undefined && (
              <span className="tag">
                评分: {s1.macro_score}
              </span>
            )}
          </div>
          {s1.core_conclusion && (
            <div className="bg-white/5 rounded-lg p-4 border border-white/5">
              <div className="text-xs text-text-muted mb-1">核心结论</div>
              <div className="text-white leading-relaxed">{s1.core_conclusion}</div>
            </div>
          )}
          <KeyValueGrid data={Object.fromEntries(Object.entries(s1).filter(([k]) => !['direction','position_coeff','macro_score','core_conclusion'].includes(k)))} />
        </SectionCard>
      )}

      {/* S2 板块分析 */}
      {s2.top_sectors && (
        <SectionCard title="行业板块分析 (S2)" icon={BarChart3} color="purple">
          <div className="space-y-3">
            {Array.isArray(s2.top_sectors) ? s2.top_sectors.map((sector: any, i: number) => (
              <div key={i} className="flex items-center gap-3 bg-white/5 rounded-lg p-3 border border-white/5">
                <span className="text-neon-purple font-mono font-bold text-sm">#{i + 1}</span>
                <span className="text-white font-medium flex-1">{typeof sector === 'string' ? sector : sector.name || JSON.stringify(sector)}</span>
                {sector.score !== undefined && (
                  <div className="flex items-center gap-2">
                    <div className="w-24 h-2 bg-white/10 rounded-full overflow-hidden">
                      <div className="h-full bg-gradient-to-r from-purple-500 to-blue-500 rounded-full" style={{ width: `${Math.min(sector.score, 100)}%` }} />
                    </div>
                    <span className="text-xs text-text-muted w-8 text-right">{sector.score}</span>
                  </div>
                )}
              </div>
            )) : (
              <KeyValueGrid data={s2} />
            )}
          </div>
        </SectionCard>
      )}

      {/* S3 个股筛选 */}
      {s3.stocks && (
        <SectionCard title="个股筛选 (S3)" icon={Search} color="blue">
          <div className="overflow-x-auto">
            <table className="table-glass">
              <thead>
                <tr>
                  <th>代码</th>
                  <th>名称</th>
                  <th>行业</th>
                  <th>PE</th>
                  <th>评分</th>
                  <th>理由</th>
                </tr>
              </thead>
              <tbody>
                {Array.isArray(s3.stocks) ? s3.stocks.map((stock: any, i: number) => (
                  <tr key={i}>
                    <td className="font-mono text-neon-cyan">{stock.code || stock.symbol || '-'}</td>
                    <td className="font-medium">{stock.name || '-'}</td>
                    <td>{stock.sector || '-'}</td>
                    <td>{stock.pe || '-'}</td>
                    <td>
                      <span className={`tag ${(stock.score || 0) >= 80 ? 'tag-bull' : (stock.score || 0) >= 60 ? 'tag-neutral' : 'tag-bear'}`}>
                        {stock.score || '-'}
                      </span>
                    </td>
                    <td className="max-w-xs truncate">{stock.reason || stock.analysis || '-'}</td>
                  </tr>
                )) : (
                  <tr><td colSpan={6} className="text-center text-text-muted">数据格式不支持表格展示</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </SectionCard>
      )}

      {/* S7 回测优化 */}
      {s7.optimization && (
        <SectionCard title="回测优化 (S7)" icon={FlaskConical} color="green">
          {Array.isArray(s7.optimization) ? (
            <div className="space-y-3">
              {s7.optimization.map((opt: any, i: number) => (
                <div key={i} className="flex items-start gap-3 bg-white/5 rounded-lg p-3 border border-white/5">
                  <CheckCircle className="w-4 h-4 text-neon-green mt-0.5 shrink-0" />
                  <div className="text-white text-sm">{typeof opt === 'string' ? opt : JSON.stringify(opt)}</div>
                </div>
              ))}
            </div>
          ) : (
            <KeyValueGrid data={s7} />
          )}
        </SectionCard>
      )}

      {/* 执行轨迹 */}
      <SectionCard title="执行轨迹" icon={Clock} color="cyan">
        <div className="space-y-2 max-h-96 overflow-y-auto">
          {state.execution_log?.map((log, i) => (
            <div key={i} className={`log-entry ${
              log.action === 'execute_complete' || log.action === 'audit' && log.status === 'pass' ? 'log-success' :
              log.action === 'retry' || log.action === 'total_audit_fail' ? 'log-warning' :
              log.action === 'max_retry_exceeded' ? 'log-error' :
              'log-info'
            }`}>
              <span className="text-neon-purple font-mono">[{log.timestamp?.split('T')[1]?.slice(0, 8) || '?'}]</span>
              {' '}
              <span className="font-medium">{log.stage}</span>
              {' '}
              <span className="text-white/70">{log.action}</span>
              {log.status && <span className={`ml-2 ${log.status === 'pass' ? 'text-neon-green' : log.status === 'fail' ? 'text-neon-red' : 'text-neon-yellow'}`}>{log.status}</span>}
              {log.problem_stage && <span className="ml-2 text-neon-red">→ {log.problem_stage}</span>}
            </div>
          )) || <div className="text-text-muted text-sm">暂无执行日志</div>}
        </div>
      </SectionCard>
    </div>
  );
}
