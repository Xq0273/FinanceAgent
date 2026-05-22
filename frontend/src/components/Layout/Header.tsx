import { Link, useLocation } from 'react-router-dom';
import { MessageOutlined, FolderOutlined, SettingOutlined } from '@ant-design/icons';

export function Header() {
  const location = useLocation();

  const isActive = (path: string) => location.pathname.startsWith(path);

  return (
    <header className="h-16 flex items-center justify-between px-6" style={{ background: 'rgba(15, 23, 42, 0.7)', backdropFilter: 'blur(16px)', borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-500 via-purple-500 to-pink-500 flex items-center justify-center shadow-lg shadow-blue-500/20">
          <span className="text-white font-bold text-lg">F</span>
        </div>
        <div>
          <h1 className="text-lg font-bold text-white">
            Finance <span className="text-gradient">Agentic</span> RAG
          </h1>
          <p className="text-xs text-slate-400">智能投研助手</p>
        </div>
      </div>

      <nav className="flex items-center gap-1">
        <Link
          to="/chat"
          className={`
            flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all duration-200
            ${isActive('/chat')
              ? 'text-blue-400'
              : 'text-slate-400 hover:text-white hover:bg-white/[0.03]'}
            transition-all duration-300
          `}
          style={isActive('/chat') ? { background: 'rgba(59,130,246,0.10)', boxShadow: '0 0 0 1px rgba(59,130,246,0.20) inset' } : {}}
        >
          <MessageOutlined />
          智能对话
        </Link>
        <Link
          to="/documents"
          className={`
            flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all duration-300
            ${isActive('/documents')
              ? 'text-blue-400'
              : 'text-slate-400 hover:text-white hover:bg-white/[0.03]'}
          `}
          style={isActive('/documents') ? { background: 'rgba(59,130,246,0.10)', boxShadow: '0 0 0 1px rgba(59,130,246,0.20) inset' } : {}}
        >
          <FolderOutlined />
          文档管理
        </Link>
      </nav>

      <div className="flex items-center gap-3">
        <button className="w-9 h-9 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 flex items-center justify-center text-slate-400 hover:text-white transition-all duration-200">
          <SettingOutlined />
        </button>
        <div className="w-9 h-9 rounded-full bg-gradient-to-br from-emerald-400 to-cyan-500 flex items-center justify-center text-white font-semibold text-sm shadow-lg shadow-emerald-500/20">
          U
        </div>
      </div>
    </header>
  );
}
