import axios from 'axios';
import type {
  DocumentIngestRequest,
  DocumentIngestResponse,
  DocumentIngestResult,
  BatchIngestResponse,
} from '../types/document';

const BASE_URL = '/api/v1';

const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 120000,
});

export const DocumentStatus = {
  PENDING: 'PENDING',
  PROCESSING: 'PROCESSING',
  COMPLETED: 'COMPLETED',
  FAILED: 'FAILED',
} as const;

export type DocumentStatus = typeof DocumentStatus[keyof typeof DocumentStatus];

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
      '/document/batch',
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

  async ingestSync(request: DocumentIngestRequest): Promise<DocumentIngestResult> {
    const response = await apiClient.post<DocumentIngestResult>(
      '/document/ingest/sync',
      request
    );
    return response.data;
  },

  async listDocuments(): Promise<{ documents: Array<{
    id: string;
    filename: string;
    file_type: string;
    file_size: number;
    upload_time: string;
    status: string;
  }> }> {
    const response = await apiClient.get<{ documents: Array<{
      id: string;
      filename: string;
      file_type: string;
      file_size: number;
      upload_time: string;
      status: string;
    }> }>('/document/list');
    return response.data;
  },

  async deleteDocument(docId: string): Promise<void> {
    await apiClient.delete(`/document/${docId}`);
  },
};
