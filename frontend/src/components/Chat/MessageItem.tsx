import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { UserOutlined, RobotOutlined } from '@ant-design/icons';
import type { ChatMessage } from '../../types/api';

interface MessageItemProps {
  message: ChatMessage;
}

export function MessageItem({ message }: MessageItemProps) {
  const isUser = message.role === 'user';
  const isSystem = message.role === 'system';

  if (isSystem) {
    return (
      <div className="flex justify-center animate-fadeIn">
        <div className="bg-amber-500/10 border border-amber-500/30 text-amber-400 px-4 py-2 rounded-xl text-sm backdrop-blur-sm">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div
      className={`flex gap-4 ${isUser ? 'flex-row-reverse animate-slideInRight' : 'animate-slideInLeft'}`}
    >
      <div
        className={`
          flex-shrink-0 w-11 h-11 rounded-2xl flex items-center justify-center shadow-lg
          ${isUser
            ? 'bg-gradient-to-br from-blue-500 to-purple-600 text-white shadow-blue-500/30'
            : 'bg-gradient-to-br from-slate-700 to-slate-800 text-white shadow-slate-500/30'}
        `}
      >
        {isUser ? <UserOutlined className="text-lg" /> : <RobotOutlined className="text-lg" />}
      </div>

      <div
        className={`
          max-w-[70%] px-5 py-4 rounded-2xl shadow-lg transition-all duration-300
          ${isUser
            ? 'bg-gradient-to-br from-blue-500/90 to-purple-600/90 text-white rounded-tr-sm hover:shadow-xl hover:shadow-blue-500/20'
            : 'bg-white/[0.06] backdrop-blur-xl border border-white/[0.06] text-slate-100 rounded-tl-sm hover:bg-white/[0.08] hover:shadow-xl hover:shadow-slate-500/10'}
        `}
        style={isUser ? {} : {
          boxShadow: '0 1px 0 rgba(255,255,255,0.06) inset, 0 8px 32px rgba(0,0,0,0.25)',
        }}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap break-words leading-relaxed">{message.content}</p>
        ) : (
          <div className="prose prose-invert prose-sm max-w-none
            prose-p:my-1
            prose-headings:my-2 prose-headings:text-white
            prose-ul:my-1 prose-li:my-0
            prose-ol:my-1
            prose-table:my-2
            prose-th:px-2 prose-th:py-1 prose-th:border-white/20
            prose-td:px-2 prose-td:py-1 prose-td:border-white/10
            prose-pre:bg-black/40 prose-pre:border prose-pre:border-white/10
            prose-code:text-blue-300 prose-code:bg-white/10 prose-code:px-1.5 prose-code:py-0.5 prose-code:rounded prose-code:before:content-none prose-code:after:content-none
          ">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
          </div>
        )}
      </div>
    </div>
  );
}
