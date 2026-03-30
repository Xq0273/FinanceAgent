import { useCallback, useEffect } from 'react';
import { useSessionStore } from '../stores/sessionStore';
import { useChatStore } from '../stores/chatStore';
import type { SessionInfo } from '../types/api';

export function useSession() {
  const {
    sessions,
    currentSessionId,
    addSession,
    setCurrentSession,
    updateSessionActivity,
    removeSession,
    setSessions,
  } = useSessionStore();

  const { setCurrentSessionId } = useChatStore();

  useEffect(() => {
    const saved = localStorage.getItem('chat_sessions');
    if (saved) {
      try {
        setSessions(JSON.parse(saved));
      } catch {
        console.error('Failed to parse saved sessions');
      }
    }
  }, [setSessions]);

  useEffect(() => {
    localStorage.setItem('chat_sessions', JSON.stringify(sessions));
  }, [sessions]);

  const createSession = useCallback(() => {
    const newSession: SessionInfo = {
      session_id: `session_${Date.now()}`,
      message_count: 0,
      created_at: new Date().toISOString(),
      last_active_at: new Date().toISOString(),
    };
    addSession(newSession);
    setCurrentSessionId(newSession.session_id);
    return newSession;
  }, [addSession, setCurrentSessionId]);

  const switchSession = useCallback(
    (sessionId: string) => {
      setCurrentSession(sessionId);
      setCurrentSessionId(sessionId);
    },
    [setCurrentSession, setCurrentSessionId]
  );

  const deleteSession = useCallback(
    (sessionId: string) => {
      localStorage.removeItem(`chat_messages_${sessionId}`);
      removeSession(sessionId);
    },
    [removeSession]
  );

  return {
    sessions,
    currentSessionId,
    createSession,
    switchSession,
    deleteSession,
    updateActivity: updateSessionActivity,
  };
}
