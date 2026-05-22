import { useNavigate, useLocation } from 'react-router-dom';
import { Button, Empty, Dropdown, type MenuProps } from 'antd';
import {
  PlusOutlined,
  MessageOutlined,
  DeleteOutlined,
  MoreOutlined,
  CommentOutlined,
} from '@ant-design/icons';
import { useSession } from '../../hooks/useSession';

export function Sidebar() {
  const navigate = useNavigate();
  const location = useLocation();
  const { sessions, currentSessionId, createSession, switchSession, deleteSession } =
    useSession();

  const handleNewChat = () => {
    const newSession = createSession();
    navigate(`/chat/${newSession.session_id}`);
  };

  const handleSelectSession = (sessionId: string) => {
    if (sessionId === currentSessionId) return;
    switchSession(sessionId);
    navigate(`/chat/${sessionId}`);
  };

  const handleDeleteSession = (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    deleteSession(sessionId);
    if (currentSessionId === sessionId) {
      navigate('/chat');
    }
  };

  const getMenuItems = (sessionId: string): MenuProps['items'] => [
    {
      key: 'delete',
      icon: <DeleteOutlined />,
      label: '删除会话',
      danger: true,
      onClick: (e) => handleDeleteSession(sessionId, e.domEvent as unknown as React.MouseEvent),
    },
  ];

  const formatTime = (isoString: string) => {
    const date = new Date(isoString);
    const now = new Date();
    const diff = now.getTime() - date.getTime();
    const days = Math.floor(diff / (1000 * 60 * 60 * 24));

    if (days === 0) return '今天';
    if (days === 1) return '昨天';
    if (days < 7) return `${days} 天前`;
    return date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' });
  };

  const isChatPage = location.pathname.startsWith('/chat');

  return (
    <aside className="w-64 flex flex-col h-full" style={{ background: 'rgba(11, 17, 32, 0.8)', backdropFilter: 'blur(16px)', borderRight: '1px solid rgba(255,255,255,0.06)', boxShadow: '1px 0 8px rgba(0,0,0,0.2) inset' }}>
      <div className="p-4">
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={handleNewChat}
          block
          size="large"
          className="h-12 text-base font-medium shadow-lg shadow-blue-500/25"
        >
          新建对话
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-2">
        {sessions.length === 0 ? (
          <Empty
            image={<CommentOutlined className="text-slate-600 text-5xl" />}
            description={
              <span className="text-slate-500 text-sm">暂无会话记录</span>
            }
            className="py-12"
          />
        ) : (
          <div className="space-y-1">
            {sessions.map((session) => {
              const isActive = currentSessionId === session.session_id && isChatPage;
              return (
                <div
                  key={session.session_id}
                  onClick={() => handleSelectSession(session.session_id)}
                  className={`
                    group flex items-center gap-3 px-3 py-3 rounded-xl cursor-pointer
                    transition-all duration-200
                    ${isActive
                      ? 'bg-gradient-to-r from-blue-500/15 to-purple-500/15 border border-blue-500/25 shadow-lg shadow-blue-500/10'
                      : 'hover:bg-white/[0.03] border border-transparent'}
                    `}
                  style={isActive ? { boxShadow: '0 1px 0 rgba(59,130,246,0.15) inset' } : {}}
                >
                  <div className={`
                    flex-shrink-0 w-10 h-10 rounded-xl flex items-center justify-center
                    ${isActive
                      ? 'bg-gradient-to-br from-blue-500 to-purple-500 text-white shadow-lg shadow-blue-500/30'
                      : 'bg-white/5 text-slate-400 group-hover:bg-white/10'}
                    transition-all duration-200
                  `}>
                    <MessageOutlined />
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className={`text-sm font-medium truncate ${isActive ? 'text-white' : 'text-slate-300'}`}>
                      {session.session_id.slice(0, 16)}...
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5 flex items-center gap-2">
                      <span>{formatTime(session.last_active_at)}</span>
                      <span className="text-slate-600">{session.message_count} 条消息</span>
                    </div>
                  </div>

                  <Dropdown
                    menu={{ items: getMenuItems(session.session_id) }}
                    trigger={['click']}
                    placement="bottomRight"
                  >
                    <Button
                      type="text"
                      size="small"
                      icon={<MoreOutlined />}
                      className={`
                        opacity-0 group-hover:opacity-100 transition-all duration-200 flex-shrink-0
                        ${isActive ? 'text-blue-400 hover:text-blue-300' : 'text-slate-500 hover:text-slate-300'}
                      `}
                      onClick={(e) => e.stopPropagation()}
                    />
                  </Dropdown>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="p-4 border-t border-white/10 bg-slate-900/50">
        <div className="text-center">
          <div className="text-xs text-slate-500 mb-1">Finance Agentic RAG</div>
          <div className="text-xs text-slate-600">v1.0.0</div>
        </div>
      </div>
    </aside>
  );
}
