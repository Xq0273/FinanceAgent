import axios from 'axios';
import type {
  DocumentIngestResponse,
  DocumentIngestResult,
  BatchIngestResponse,
} from '../types/document';
import { API_BASE_URL } from './config';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000,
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

export const documentApi = {
  async uploadAndIngest(
    file: File,
    indexName: string = '',
    onProgress?: (percent: number) => void
  ): Promise<DocumentIngestResponse> {
    const formData = new FormData();
    formData.append('file', file);
    if (indexName) {
      formData.append('index_name', indexName);
    }

    const response = await apiClient.post<DocumentIngestResponse>(
      '/document/upload_and_ingest',
      formData,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (progressEvent) => {
          if (progressEvent.total && onProgress) {
            const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total);
            onProgress(percent);
          }
        },
      }
    );
    return response.data;
  },

  async uploadBatch(
    files: File[],
    indexName: string = ''
  ): Promise<BatchIngestResponse> {
    const formData = new FormData();
    files.forEach((file) => {
      formData.append('files', file);
    });
    if (indexName) {
      formData.append('index_name', indexName);
    }

    const response = await apiClient.post<BatchIngestResponse>(
      '/document/upload_batch',
      formData,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
      }
    );
    return response.data;
  },

  async getTaskStatus(taskId: string): Promise<DocumentIngestResult> {
    const response = await apiClient.get<DocumentIngestResult>(
      `/document/status/${taskId}`
    );
    return response.data;
  },
};
