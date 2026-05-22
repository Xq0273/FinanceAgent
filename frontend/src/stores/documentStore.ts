import { create } from 'zustand';
import { documentApi } from '../api/document';
import type { UploadTask } from '../types/document';

interface DocumentState {
  uploadTasks: UploadTask[];
  loading: boolean;
  error: string | null;

  uploadSingle: (file: File, indexName?: string) => Promise<void>;
  uploadBatch: (files: File[], indexName?: string) => Promise<UploadTask[]>;
  updateTaskStatus: (taskId: string, partial: Partial<UploadTask>) => void;
  removeTask: (taskId: string) => void;
  clearCompleted: () => void;
  clearError: () => void;
}

export const useDocumentStore = create<DocumentState>((set, get) => ({
  uploadTasks: [],
  loading: false,
  error: null,

  uploadSingle: async (file: File, indexName?: string) => {
    set({ loading: true, error: null });
    try {
      const resp = await documentApi.uploadAndIngest(file, indexName || '');
      const task: UploadTask = {
        taskId: resp.task_id,
        fileName: file.name,
        status: resp.status.toUpperCase() as UploadTask['status'],
        progress: 0,
        indexName: indexName,
        startTime: Date.now(),
      };
      set((s) => ({ uploadTasks: [task, ...s.uploadTasks], loading: false }));
    } catch (e) {
      set({ error: '上传失败', loading: false });
      throw e;
    }
  },

  uploadBatch: async (files: File[], indexName?: string) => {
    set({ loading: true, error: null });
    try {
      const resp = await documentApi.uploadBatch(files, indexName || '');
      const tasks: UploadTask[] = resp.task_ids.map((tid, i) => ({
        taskId: tid,
        fileName: files[i]?.name || `file_${i}`,
        status: resp.status.toUpperCase() as UploadTask['status'],
        progress: 0,
        indexName: indexName,
        startTime: Date.now(),
      }));
      set((s) => ({ uploadTasks: [...tasks, ...s.uploadTasks], loading: false }));
      return tasks;
    } catch (e) {
      set({ error: '批量上传失败', loading: false });
      throw e;
    }
  },

  updateTaskStatus: (taskId: string, partial: Partial<UploadTask>) => {
    set((s) => ({
      uploadTasks: s.uploadTasks.map((t) =>
        t.taskId === taskId ? { ...t, ...partial } : t
      ),
    }));
  },

  removeTask: (taskId: string) => {
    set((s) => ({
      uploadTasks: s.uploadTasks.filter((t) => t.taskId !== taskId),
    }));
  },

  clearCompleted: () => {
    set((s) => ({
      uploadTasks: s.uploadTasks.filter(
        (t) => t.status !== 'COMPLETED' && t.status !== 'FAILED'
      ),
    }));
  },

  clearError: () => set({ error: null }),
}));
