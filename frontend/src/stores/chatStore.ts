import { create } from 'zustand';
import type { ChatMessage, StreamChunk } from '../types/api';

interface ChatState {
  messages: ChatMessage[];
  currentSessionId: string;
  isStreaming: boolean;
  agentStatus: string;
  draftContent: string | null;
  showApprovalModal: boolean;
  pendingApprovalSessionId: string | null;
  sources: Array<Record<string, unknown>>;
  error: string | null;

  addMessage: (message: ChatMessage) => void;
  updateLastAssistantMessage: (content: string) => void;
  setStreaming: (streaming: boolean) => void;
  setAgentStatus: (status: string) => void;
  setDraftContent: (draft: string | null) => void;
  showApproval: (sessionId: string, draft: string) => void;
  hideApproval: () => void;
  setSources: (sources: Array<Record<string, unknown>>) => void;
  setCurrentSessionId: (sessionId: string) => void;
  clearMessages: () => void;
  setError: (error: string | null) => void;
  handleStreamChunk: (chunk: StreamChunk) => void;
  reset: () => void;
  saveCurrentSessionMessages: () => void;
  loadSessionMessages: (sessionId: string) => void;
}

const STORAGE_KEY_PREFIX = 'chat_messages_';

const getStorageKey = (sessionId: string) => `${STORAGE_KEY_PREFIX}${sessionId}`;

const loadMessagesFromStorage = (sessionId: string): ChatMessage[] => {
  try {
    const saved = localStorage.getItem(getStorageKey(sessionId));
    return saved ? JSON.parse(saved) : [];
  } catch {
    return [];
  }
};

const saveMessagesToStorage = (sessionId: string, messages: ChatMessage[]) => {
  try {
    localStorage.setItem(getStorageKey(sessionId), JSON.stringify(messages));
  } catch (error) {
    console.error('Failed to save messages:', error);
  }
};

const initialState = {
  messages: [] as ChatMessage[],
  currentSessionId: 'default',
  isStreaming: false,
  agentStatus: '',
  draftContent: null as string | null,
  showApprovalModal: false,
  pendingApprovalSessionId: null as string | null,
  sources: [] as Array<Record<string, unknown>>,
  error: null as string | null,
};

export const useChatStore = create<ChatState>((set, get) => ({
  ...initialState,

  addMessage: (message) =>
    set((state) => {
      const newMessages = [...state.messages, message];
      saveMessagesToStorage(state.currentSessionId, newMessages);
      return { messages: newMessages };
    }),

  updateLastAssistantMessage: (content) =>
    set((state) => {
      const messages = [...state.messages];
      const lastIndex = messages.length - 1;
      if (lastIndex >= 0 && messages[lastIndex].role === 'assistant') {
        messages[lastIndex] = {
          ...messages[lastIndex],
          content,
          timestamp: messages[lastIndex].timestamp || new Date().toISOString(),
        };
        saveMessagesToStorage(state.currentSessionId, messages);
      }
      return { messages };
    }),

  setStreaming: (streaming) => set({ isStreaming: streaming }),

  setAgentStatus: (status) => set({ agentStatus: status }),

  setDraftContent: (draft) => set({ draftContent: draft }),

  showApproval: (sessionId, draft) =>
    set({
      showApprovalModal: true,
      pendingApprovalSessionId: sessionId,
      draftContent: draft,
    }),

  hideApproval: () =>
    set({
      showApprovalModal: false,
      pendingApprovalSessionId: null,
      draftContent: null,
    }),

  setSources: (sources) => set({ sources }),

  setCurrentSessionId: (sessionId) => {
    const { currentSessionId, messages, saveCurrentSessionMessages } = get();

    if (currentSessionId !== sessionId) {
      saveCurrentSessionMessages();
      const loadedMessages = loadMessagesFromStorage(sessionId);
      set({
        currentSessionId: sessionId,
        messages: loadedMessages,
        error: null,
        agentStatus: '',
      });
    }
  },

  clearMessages: () => {
    const { currentSessionId } = get();
    saveMessagesToStorage(currentSessionId, []);
    set({ messages: [] });
  },

  setError: (error) => set({ error }),

  handleStreamChunk: (chunk) => {
    if (chunk.status === 'requires_approval' && chunk.draft_content) {
      const { currentSessionId, showApproval } = get();
      showApproval(currentSessionId, chunk.draft_content);
      set({ isStreaming: false, agentStatus: '' });
      return;
    }

    if (chunk.agent_status) {
      set({ agentStatus: chunk.agent_status });
    }

    if (chunk.error) {
      set((state) => {
        const lastMsg = state.messages[state.messages.length - 1];
        const updatedMessages = lastMsg && lastMsg.role === 'assistant'
          ? state.messages.map((m, i) =>
              i === state.messages.length - 1
                ? { ...m, content: m.content + `\n\n**错误**: ${chunk.error}` }
                : m
            )
          : state.messages;
        saveMessagesToStorage(state.currentSessionId, updatedMessages);
        return { error: chunk.error, isStreaming: false, agentStatus: '', messages: updatedMessages };
      });
      return;
    }

    if (chunk.content) {
      set((state) => {
        const lastMsg = state.messages[state.messages.length - 1];
        let newMessages: ChatMessage[];
        if (lastMsg && lastMsg.role === 'assistant') {
          newMessages = state.messages.map((m, i) =>
            i === state.messages.length - 1
              ? { ...m, content: m.content + chunk.content! }
              : m
          );
        } else {
          newMessages = [
            ...state.messages,
            {
              role: 'assistant' as const,
              content: chunk.content!,
              timestamp: new Date().toISOString(),
            },
          ];
        }
        saveMessagesToStorage(state.currentSessionId, newMessages);
        return { messages: newMessages };
      });
    }

    if (chunk.done) {
      set({ isStreaming: false, agentStatus: '' });
    }
  },

  reset: () => set(initialState),

  saveCurrentSessionMessages: () => {
    const { currentSessionId, messages } = get();
    saveMessagesToStorage(currentSessionId, messages);
  },

  loadSessionMessages: (sessionId) => {
    const messages = loadMessagesFromStorage(sessionId);
    set({ currentSessionId: sessionId, messages, error: null, agentStatus: '' });
  },
}));
