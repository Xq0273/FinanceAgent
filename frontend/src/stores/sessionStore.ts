import { create } from 'zustand';
import type { SessionInfo } from '../types/api';

interface SessionState {
  sessions: SessionInfo[];
  currentSessionId: string;

  addSession: (session: SessionInfo) => void;
  setCurrentSession: (sessionId: string) => void;
  updateSessionActivity: (sessionId: string) => void;
  removeSession: (sessionId: string) => void;
  setSessions: (sessions: SessionInfo[]) => void;
}

export const useSessionStore = create<SessionState>((set) => ({
  sessions: [],
  currentSessionId: 'default',

  addSession: (session) =>
    set((state) => {
      const exists = state.sessions.find((s) => s.session_id === session.session_id);
      if (exists) return state;
      return { sessions: [session, ...state.sessions] };
    }),

  setCurrentSession: (sessionId) => set({ currentSessionId: sessionId }),

  updateSessionActivity: (sessionId) =>
    set((state) => ({
      sessions: state.sessions.map((s) =>
        s.session_id === sessionId
          ? { ...s, last_active_at: new Date().toISOString(), message_count: s.message_count + 1 }
          : s
      ),
    })),

  removeSession: (sessionId) =>
    set((state) => ({
      sessions: state.sessions.filter((s) => s.session_id !== sessionId),
      currentSessionId: state.currentSessionId === sessionId ? 'default' : state.currentSessionId,
    })),

  setSessions: (sessions) => set({ sessions }),
}));