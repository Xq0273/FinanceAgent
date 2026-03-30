import { useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { ChatPanel } from '../components/Chat/ChatPanel';
import { useChatStore } from '../stores/chatStore';
import { useSessionStore } from '../stores/sessionStore';

export function ChatPage() {
  const { sessionId } = useParams<{ sessionId?: string }>();
  const { setCurrentSessionId } = useChatStore();
  const { setCurrentSession } = useSessionStore();

  useEffect(() => {
    if (sessionId) {
      setCurrentSession(sessionId);
      setCurrentSessionId(sessionId);
    }
  }, [sessionId, setCurrentSessionId, setCurrentSession]);

  return <ChatPanel />;
}
