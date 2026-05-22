import { FileTextOutlined } from '@ant-design/icons';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useChatStore } from '../../stores/chatStore';

export function DraftPanel() {
  const { draftContent, agentStatus, isStreaming } = useChatStore();

  if (!draftContent && (!isStreaming || !agentStatus?.includes('writer'))) {
    return null;
  }

  return (
    <div className="w-96 border-l border-white/10 bg-slate-900/80 flex flex-col h-full">
      <div className="flex items-center gap-2 px-4 py-3 border-b border-white/10">
        <FileTextOutlined className="text-blue-400" />
        <span className="text-sm font-medium text-white">报告草稿</span>
      </div>
      <div className="flex-1 overflow-y-auto p-4">
        {draftContent ? (
          <div className="prose prose-invert prose-sm max-w-none">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{draftContent}</ReactMarkdown>
          </div>
        ) : (
          <div className="flex items-center justify-center h-full text-slate-500 text-sm">
            等待 writer 节点生成草稿...
          </div>
        )}
      </div>
    </div>
  );
}
