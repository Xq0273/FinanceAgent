import { useState, useRef, useEffect } from 'react';
import { Input, Button, Tooltip, message } from 'antd';
import { SendOutlined, StopOutlined, ClearOutlined } from '@ant-design/icons';
import { useChatStream } from '../../hooks/useChatStream';
import { useChatStore } from '../../stores/chatStore';
import { useSession } from '../../hooks/useSession';

const { TextArea } = Input;

export function InputArea() {
  const [inputValue, setInputValue] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const { sendMessage, abort } = useChatStream();
  const { isStreaming, clearMessages, messages } = useChatStore();
  const { currentSessionId } = useSession();
  const textAreaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    textAreaRef.current?.focus();
  }, [messages.length]);

  const handleSend = async () => {
    if (!inputValue.trim() || isStreaming || isSubmitting) return;

    const query = inputValue.trim();
    setInputValue('');
    setIsSubmitting(true);

    try {
      await sendMessage(query);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleClear = () => {
    if (isStreaming) {
      message.warning('请先停止生成后再清空对话');
      return;
    }
    clearMessages();
    message.success('对话已清空');
  };

  const canSend = inputValue.trim().length > 0 && !isStreaming && !isSubmitting;
  const hasMessages = messages.length > 0;

  return (
    <div className="bg-slate-900/80 backdrop-blur-xl border-t border-white/10 p-4">
      <div className="max-w-4xl mx-auto">
        <div className="flex gap-3 items-end">
          <div className="flex-1 relative">
            <TextArea
              ref={textAreaRef}
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="输入您的问题，按 Enter 发送，Shift+Enter 换行..."
              autoSize={{ minRows: 1, maxRows: 4 }}
              disabled={isStreaming}
              className="!bg-slate-800/50 !border-white/10 !text-white !text-base !rounded-xl !py-3 !px-4"
            />
          </div>

          <div className="flex gap-2 pb-1">
            {hasMessages && !isStreaming && (
              <Tooltip title="清空对话">
                <Button
                  icon={<ClearOutlined />}
                  onClick={handleClear}
                  className="!bg-slate-800/50 !border-white/10 !text-slate-400 hover:!text-white !h-10 !w-10 !flex !items-center !justify-center"
                />
              </Tooltip>
            )}

            <Tooltip title={isStreaming ? '停止生成' : canSend ? '发送消息' : '请输入内容'}>
              <Button
                type="primary"
                icon={isStreaming ? <StopOutlined /> : <SendOutlined />}
                onClick={isStreaming ? abort : handleSend}
                loading={isSubmitting}
                disabled={!canSend && !isStreaming}
                className={`
                  h-10 w-10 !flex !items-center !justify-center !rounded-xl
                  ${isStreaming
                    ? '!bg-red-500/80 hover:!bg-red-500 !border-0'
                    : '!bg-gradient-to-r !from-blue-500 !to-purple-600 hover:!from-blue-600 hover:!to-purple-700 !border-0'}
                `}
              />
            </Tooltip>
          </div>
        </div>

        <div className="mt-3 flex justify-between items-center text-xs text-slate-500">
          <div className="flex items-center gap-4">
            <span className="flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full bg-slate-600"></span>
              会话: {currentSessionId.slice(0, 12)}...
            </span>
            {isStreaming && (
              <span className="flex items-center gap-1.5 text-blue-400">
                <span className="w-2 h-2 bg-blue-400 rounded-full animate-pulse"></span>
                生成中
              </span>
            )}
          </div>
          <span className="text-slate-600">
            {inputValue.length > 0 && `${inputValue.length} 字符`}
          </span>
        </div>
      </div>
    </div>
  );
}
