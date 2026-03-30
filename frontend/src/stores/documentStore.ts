import { create } from 'zustand';
import type { Document } from '../types/api';
import { documentApi } from '../api/document';

interface DocumentState {
  documents: Document[];
  loading: boolean;
  error: string | null;

  fetchDocuments: () => Promise<void>;
  uploadDocument: (file: File, indexName?: string) => Promise<void>;
  deleteDocument: (docId: string) => Promise<void>;
}

export const useDocumentStore = create<DocumentState>((set, get) => ({
  documents: [],
  loading: false,
  error: null,

  fetchDocuments: async () => {
    set({ loading: true, error: null });
    try {
      const response = await documentApi.listDocuments();
      set({ documents: response.documents || [], loading: false });
    } catch (error) {
      set({ error: '获取文档列表失败', loading: false });
      console.error('Failed to fetch documents:', error);
    }
  },

  uploadDocument: async (file: File, indexName?: string) => {
    set({ loading: true, error: null });
    try {
      await documentApi.uploadAndIngest(file, indexName || '');
      await get().fetchDocuments();
    } catch (error) {
      set({ error: '上传文档失败', loading: false });
      throw error;
    }
  },

  deleteDocument: async (docId: string) => {
    set({ loading: true, error: null });
    try {
      await documentApi.deleteDocument(docId);
      await get().fetchDocuments();
    } catch (error) {
      set({ error: '删除文档失败', loading: false });
      throw error;
    }
  },
}));
