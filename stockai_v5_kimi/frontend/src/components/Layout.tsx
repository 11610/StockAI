import { Link, useLocation } from 'react-router-dom';
import { BarChart3, Activity, Home } from 'lucide-react';

export default function Layout({ children }: { children: React.ReactNode }) {
  const location = useLocation();

  const navItems = [
    { path: '/', label: 'Dashboard', icon: Home },
    { path: '/quality', label: 'AI 质量分析', icon: Activity },
  ];

  return (
    <div className="min-h-screen relative">
      {/* 粒子背景 */}
      <div className="particle-bg">
        {Array.from({ length: 20 }).map((_, i) => (
          <div
            key={i}
            className="particle"
            style={{
              left: `${Math.random() * 100}%`,
              animationDelay: `${Math.random() * 15}s`,
              animationDuration: `${12 + Math.random() * 8}s`,
              width: `${2 + Math.random() * 4}px`,
              height: `${2 + Math.random() * 4}px`,
              background: `rgba(${150 + Math.random() * 105}, ${100 + Math.random() * 155}, ${255}, ${0.2 + Math.random() * 0.3})`,
            }}
          />
        ))}
      </div>

      {/* 顶部导航 */}
      <nav className="sticky top-0 z-50 glass-card rounded-none border-t-0 border-x-0 border-b border-white/5">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            <Link to="/" className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-purple-500 to-blue-500 flex items-center justify-center neon-glow-purple">
                <BarChart3 className="w-5 h-5 text-white" />
              </div>
              <span className="text-xl font-bold neon-text">StockAI</span>
              <span className="text-xs text-text-muted bg-white/5 px-2 py-0.5 rounded-full border border-white/5">
                v5.1
              </span>
            </Link>

            <div className="flex items-center gap-1">
              {navItems.map((item) => {
                const Icon = item.icon;
                const active = location.pathname === item.path;
                return (
                  <Link
                    key={item.path}
                    to={item.path}
                    className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                      active
                        ? 'text-white bg-white/10 border border-purple-500/30'
                        : 'text-text-secondary hover:text-white hover:bg-white/5'
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    {item.label}
                  </Link>
                );
              })}
            </div>
          </div>
        </div>
      </nav>

      {/* 主内容 */}
      <main className="relative z-10 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {children}
      </main>
    </div>
  );
}
