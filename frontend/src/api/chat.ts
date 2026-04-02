import axios from 'axios';
import type {
  ChatRequest,
  ApprovalRequest,
  ChatResponse,
  StreamChunk,
} from '../types/api';

const BASE_URL = '/api/v1';

const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 60000,
});

export const chatApi = {
  async streamChat(
    request: ChatRequest,
    onChunk: (chunk: StreamChunk) => void
  ): Promise<void> {
    const response = await fetch(`${BASE_URL}/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
    });

    if (!response.body) {
      throw new Error('No response body');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      const text = decoder.decode(value);
      const lines = text.split('\n').filter((line) => line.startsWith('data: '));

      for (const line of lines) {
        try {
          const data = JSON.parse(line.slice(6)) as StreamChunk;
          onChunk(data);
          if (data.done) break;
        } catch {
          continue;
        }
      }
    }
  },

  async syncChat(request: ChatRequest): Promise<ChatResponse> {
    const response = await apiClient.post<ChatResponse>('/chat/sync', request);
    return response.data;
  },

  async approve(
    request: ApprovalRequest,
    onChunk?: (chunk: StreamChunk) => void
  ): Promise<void> {
    const response = await fetch(`${BASE_URL}/chat/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
    });

    if (!response.body) {
      throw new Error('No response body');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      const text = decoder.decode(value);
      const lines = text.split('\n').filter((line) => line.startsWith('data: '));

      for (const line of lines) {
        try {
          const data = JSON.parse(line.slice(6)) as StreamChunk;
          if (onChunk) {
            onChunk(data);
          }
          if (data.done) break;
        } catch {
          continue;
        }
      }
    }
  },
};