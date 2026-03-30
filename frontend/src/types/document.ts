export type DocumentStatus = 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED';

export interface DocumentIngestRequest {
  file_path: string;
  index_name?: string;
}

export interface DocumentIngestResponse {
  task_id: string;
  file_name: string;
  status: DocumentStatus;
  message?: string;
}

export interface DocumentIngestResult {
  task_id: string;
  file_name: string;
  index_name: string;
  inserted_count: number;
  duration_seconds: number;
  status: DocumentStatus;
  error_message?: string;
}

export interface BatchIngestRequest {
  file_paths: string[];
  index_name?: string;
}

export interface BatchIngestResponse {
  batch_id: string;
  total_files: number;
  task_ids: string[];
  status: DocumentStatus;
}

export interface UploadTask {
  taskId: string;
  fileName: string;
  status: DocumentStatus;
  progress: number;
  indexName?: string;
  insertedCount?: number;
  errorMessage?: string;
  startTime: number;
}