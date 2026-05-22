import axios from 'axios';
import type {
  ChatRequest,
  ApprovalRequest,
  ChatResponse,
  StreamChunk,
} from '../types/api';
import { API_BASE_URL } from './config';
import { parseSSEStream } from '../utils/sseParser';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
});

const errorMessages: Record<number, string> = {
  504: '请求超时，请重试',
  502: 'AI 模型暂时不可用，已切换到备用模型',
  500: '服务器内部错误，请重试',
  429: '请求过于频繁，请稍后再试',
  503: '服务暂时不可用，请稍后重试',
};

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response) {
      const msg = errorMessages[error.response.status] || `请求失败 (${error.response.status})`;
      return Promise.reject(new Error(msg));
    }
    if (error.code === 'ECONNABORTED') {
      return Promise.reject(new Error('请求超时，请检查网络后重试'));
    }
    return Promise.reject(error);
  }
);

const SSE_RETRY_MAX = 3;
const SSE_RETRY_BASE_MS = 1000;

async function readSSEStream(
  response: Response,
  onChunk: (chunk: StreamChunk) => void
): Promise<void> {
  if (!response.body) {
    throw new Error('No response body');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  await parseSSEStream(reader, decoder, onChunk);
}

async function sseFetchWithRetry(
  url: string,
  body: object,
  onChunk: (chunk: StreamChunk) => void,
  retries = SSE_RETRY_MAX
): Promise<void> {
  let lastError: Error | null = null;

  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      }

      await readSSEStream(response, onChunk);
      return;
    } catch (error) {
      lastError = error instanceof Error ? error : new Error(String(error));
      if (attempt < retries) {
        await new Promise((r) => setTimeout(r, SSE_RETRY_BASE_MS * Math.pow(2, attempt)));
      }
    }
  }

  throw lastError || new Error('SSE connection failed');
}

export const chatApi = {
  async streamChat(
    request: ChatRequest,
    onChunk: (chunk: StreamChunk) => void
  ): Promise<void> {
    await sseFetchWithRetry(`${API_BASE_URL}/chat/stream`, request, onChunk);
  },

  async syncChat(request: ChatRequest): Promise<ChatResponse> {
    const response = await apiClient.post<ChatResponse>('/chat/sync', request);
    return response.data;
  },

  async approve(
    request: ApprovalRequest,
    onChunk?: (chunk: StreamChunk) => void
  ): Promise<void> {
    if (!onChunk) return;
    await sseFetchWithRetry(`${API_BASE_URL}/chat/approve`, request, onChunk, 1);
  },
};