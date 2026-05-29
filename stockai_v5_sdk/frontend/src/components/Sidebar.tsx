import { LayoutDashboard, FileText, BarChart3, PlayCircle, Sparkles } from 'lucide-react'
import type { ViewType } from '../App'

interface SidebarProps {
  currentView: ViewType
  onViewChange: (view: ViewType) => void
}

const navItems: { id: ViewType; label: string; icon: React.ElementType }[] = [
  { id: 'dashboard', label: '总览', icon: LayoutDashboard },
  { id: 'reports', label: '投研报告', icon: FileText },
  { id: 'quality', label: 'AI 质量分析', icon: BarChart3 },
  { id: 'pipeline', label: '流水线控制', icon: PlayCircle },
]

export default function Sidebar({ currentView, onViewChange }: SidebarProps) {
  return (
    <aside className="w-64 flex-shrink-0 flex flex-col" style={{
      background: 'rgba(10, 10, 26, 0.9)',
      borderRight: '1px solid rgba(139, 92, 246, 0.2)',
      backdropFilter: 'blur(12px)',
    }}>
      {/* Logo */}
      <div className="p-6 flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl flex items-center justify-center"
          style={{ background: 'linear-gradient(135deg, #bc13fe, #ff006e)' }}>
          <Sparkles className="w-5 h-5 text-white" />
        </div>
        <div>
          <h1 className="text-lg font-bold text-white anime-glow-text">StockAI</h1>
          <p className="text-xs" style={{ color: '#94a3b8' }}>v5.1 智能投研</p>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-3 py-4 space-y-1">
        {navItems.map((item) => {
          const Icon = item.icon
          const isActive = currentView === item.id
          return (
            <button
              key={item.id}
              onClick={() => onViewChange(item.id)}
              className={`w-full flex items-center gap-3 px-4 py-3 rounded-xl text-sm font-medium transition-all duration-200 ${
                isActive
                  ? 'text-white'
                  : 'text-gray-400 hover:text-white hover:bg-white/5'
              }`}
              style={isActive ? {
                background: 'linear-gradient(135deg, rgba(188, 19, 254, 0.2), rgba(255, 0, 110, 0.15))',
                border: '1px solid rgba(188, 19, 254, 0.3)',
              } : {}}
            >
              <Icon className="w-5 h-5" style={isActive ? { color: '#ff006e' } : {}} />
              {item.label}
              {isActive && (
                <div className="ml-auto w-1.5 h-1.5 rounded-full" style={{ background: '#ff006e', boxShadow: '0 0 6px #ff006e' }} />
              )}
            </button>
          )
        })}
      </nav>

      {/* Footer info */}
      <div className="p-4 m-4 rounded-xl" style={{
        background: 'rgba(188, 19, 254, 0.1)',
        border: '1px solid rgba(188, 19, 254, 0.2)',
      }}>
        <div className="flex items-center gap-2 mb-2">
          <div className="status-dot status-dot-success" />
          <span className="text-xs font-medium" style={{ color: '#10b981' }}>系统运行中</span>
        </div>
        <p className="text-xs" style={{ color: '#64748b' }}>OpenAI Agent SDK + 手写状态机</p>
      </div>
    </aside>
  )
}
