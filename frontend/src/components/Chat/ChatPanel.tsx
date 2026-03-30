import { MessageList } from './MessageList';
import { InputArea } from './InputArea';
import { ApprovalModal } from '../Common/ApprovalModal';

export function ChatPanel() {
  return (
    <div className="h-full flex flex-col bg-slate-900/50">
      <MessageList />
      <InputArea />
      <ApprovalModal />
    </div>
  );
}
