import { MessageList } from './MessageList';
import { InputArea } from './InputArea';
import { DraftPanel } from './DraftPanel';
import { ApprovalModal } from '../Common/ApprovalModal';
import { useChatStore } from '../../stores/chatStore';

export function ChatPanel() {
  const { draftContent, isStreaming, agentStatus } = useChatStore();
  const showDraft = Boolean(draftContent) || (isStreaming && agentStatus?.includes('writer'));

  return (
    <div className="h-full flex bg-transparent">
      <div className="flex-1 flex flex-col min-w-0">
        <MessageList />
        <InputArea />
      </div>
      {showDraft && <DraftPanel />}
      <ApprovalModal />
    </div>
  );
}
