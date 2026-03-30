import { Spin } from 'antd';
import { LoadingOutlined } from '@ant-design/icons';
import { useChatStore } from '../../stores/chatStore';

export function AgentStatus() {
  const { agentStatus, isStreaming } = useChatStore();

  if (!isStreaming || !agentStatus) {
    return null;
  }

  return (
    <div className="flex items-center gap-2 px-4 py-2 text-sm text-slate-400 bg-slate-800/50 rounded-lg border border-white/5">
      <Spin indicator={<LoadingOutlined spin className="text-blue-400" />} size="small" />
      <span>{agentStatus}</span>
    </div>
  );
}
