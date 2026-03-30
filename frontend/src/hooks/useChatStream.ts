import { useCallback, useRef } from 'react';
import { chatApi } from '../api/chat';
import { useChatStore } from '../stores/chatStore';
import type { ChatRequest, StreamChunk } from '../types/api';

export function useChatStream() {
  const abortControllerRef = useRef<AbortController | null>(null);

  const { addMessage, setStreaming, handleStreamChunk, currentSessionId, setError } =
    useChatStore();

  const sendMessage = useCallback(
    async (query: string, userId?: string | null) => {
      if (!query.trim()) return;

      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }

      abortControllerRef.current = new AbortController();

      const request: ChatRequest = {
        query: query.trim(),
        session_id: currentSessionId,
        user_id: userId,
        stream: true,
      };

      addMessage({
        role: 'user',
        content: query.trim(),
        timestamp: new Date().toISOString(),
      });

      setStreaming(true);
      setError(null);

      let assistantMessageAdded = false;

      try {
        await chatApi.streamChat(request, (chunk: StreamChunk) => {
          if (!assistantMessageAdded && chunk.content) {
            assistantMessageAdded = true;
          }
          handleStreamChunk(chunk);
        });
      } catch (error) {
        if ((error as Error).name !== 'AbortError') {
          console.error('Stream error:', error);
          handleStreamChunk({
            error: (error as Error).message || 'Stream failed',
          } as StreamChunk);
        }
      } finally {
        setStreaming(false);
        abortControllerRef.current = null;
      }
    },
    [addMessage, setStreaming, handleStreamChunk, currentSessionId, setError]
  );

  const abort = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
      setStreaming(false);
    }
  }, [setStreaming]);

  return { sendMessage, abort };
}
