import { useEffect, useRef } from 'react';
import { Spin } from 'antd';
import { RobotOutlined } from '@ant-design/icons';
import { MessageItem } from './MessageItem';
import { AgentStatus } from './AgentStatus';
import { ToolPreviewCard } from './ToolPreviewCard';
import { useChatStore } from '../../stores/chatStore';

export function MessageList() {
  const { messages, isStreaming, agentStatus, toolPreviews } = useChatStore();
  const bottomRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isStreaming]);

  if (messages.length === 0) {
    return (
      <div className="flex-1 flex items-center justify-center">
        <div className="text-center px-6">
          <div className="w-24 h-24 mx-auto mb-6 rounded-full bg-gradient-to-br from-blue-500/20 to-purple-500/20 flex items-center justify-center animate-breathe">
            <RobotOutlined className="text-4xl text-blue-400" />
          </div>
          <h2 className="text-2xl font-bold text-white mb-2 animate-fadeIn">开始智能对话</h2>
          <p className="text-slate-400 max-w-md">
            输入您的问题，AI 助手将基于文档知识库为您提供专业的金融投研分析
          </p>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="flex-1 overflow-y-auto px-4 py-6"
    >
      <div className="max-w-4xl mx-auto space-y-6">
        {messages.map((message) => (
          <MessageItem key={message.timestamp || `${message.role}-${Math.random()}`} message={message} />
        ))}

        {isStreaming && toolPreviews.length > 0 && (
          <div className="flex gap-4 animate-fadeIn">
            <div className="flex-shrink-0 w-11 h-11 rounded-2xl bg-gradient-to-br from-slate-700 to-slate-800 text-white flex items-center justify-center shadow-lg shadow-slate-500/30">
              <RobotOutlined className="text-lg" />
            </div>
            <div className="flex-1 min-w-0 space-y-2">
              {toolPreviews.map((preview, i) => (
                <ToolPreviewCard key={`${preview.tool_name}-${i}`} preview={preview} />
              ))}
            </div>
          </div>
        )}

        {isStreaming && messages[messages.length - 1]?.role === 'user' && !toolPreviews.length && (
          <div className="flex gap-4 animate-fadeIn">
            <div className="flex-shrink-0 w-11 h-11 rounded-2xl bg-gradient-to-br from-slate-700 to-slate-800 text-white flex items-center justify-center shadow-lg shadow-slate-500/30">
              <RobotOutlined className="text-lg" />
            </div>
            <div className="bg-white/10 border border-white/10 backdrop-blur-sm px-5 py-4 rounded-2xl rounded-tl-sm shadow-lg">
              <div className="flex items-center gap-3">
                <Spin indicator={<RobotOutlined spin className="text-blue-400" />} size="small" />
                <span className="text-slate-400 text-sm">
                  {agentStatus || '正在思考...'}
                </span>
              </div>
            </div>
          </div>
        )}

        <AgentStatus />

        <div ref={bottomRef} />
      </div>
    </div>
  );
}
