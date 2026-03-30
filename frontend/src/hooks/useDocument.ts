import { useCallback, useRef } from 'react';
import { documentApi } from '../api/document';
import { useDocumentStore } from '../stores/documentStore';
import type { UploadTask, DocumentStatus } from '../types/document';

const POLL_INTERVAL = 2000;

export function useDocument() {
  const {
    tasks,
    isUploading,
    addTask,
    updateTaskStatus,
    removeTask,
    clearCompletedTasks,
    setUploading,
  } = useDocumentStore();

  const pollIntervalsRef = useRef<Map<string, ReturnType<typeof setInterval>>>(new Map());

  const pollTaskStatus = useCallback(
    (taskId: string) => {
      const interval = setInterval(async () => {
        try {
          const result = await documentApi.getTaskStatus(taskId);
          updateTaskStatus(taskId, result.status, {
            insertedCount: result.inserted_count,
            errorMessage: result.error_message,
          });

          if (result.status === 'COMPLETED' || result.status === 'FAILED') {
            clearInterval(interval);
            pollIntervalsRef.current.delete(taskId);
          }
        } catch (error) {
          console.error(`Polling task ${taskId} failed:`, error);
        }
      }, POLL_INTERVAL);

      pollIntervalsRef.current.set(taskId, interval);
    },
    [updateTaskStatus]
  );

  const uploadDocument = useCallback(
    async (file: File, indexName: string = '') => {
      setUploading(true);

      try {
        const response = await documentApi.uploadAndIngest(file, indexName);
        const taskId = response.task_id;

        const task: UploadTask = {
          taskId,
          fileName: file.name,
          status: 'PENDING' as DocumentStatus,
          progress: 0,
          indexName,
          startTime: Date.now(),
        };

        addTask(task);
        pollTaskStatus(taskId);
      } catch (error) {
        console.error('Upload failed:', error);
      } finally {
        setUploading(false);
      }
    },
    [addTask, updateTaskStatus, pollTaskStatus, setUploading]
  );

  const uploadBatch = useCallback(
    async (files: File[], indexName: string = '') => {
      setUploading(true);

      try {
        const response = await documentApi.uploadBatch(files, indexName);
        response.task_ids.forEach((taskId) => {
          const task: UploadTask = {
            taskId,
            fileName: files[response.task_ids.indexOf(taskId)].name,
            status: 'PENDING' as DocumentStatus,
            progress: 0,
            indexName,
            startTime: Date.now(),
          };
          addTask(task);
          pollTaskStatus(taskId);
        });
      } catch (error) {
        console.error('Batch upload failed:', error);
      } finally {
        setUploading(false);
      }
    },
    [addTask, updateTaskStatus, pollTaskStatus, setUploading]
  );

  const cancelUpload = useCallback(
    (taskId: string) => {
      const interval = pollIntervalsRef.current.get(taskId);
      if (interval) {
        clearInterval(interval);
        pollIntervalsRef.current.delete(taskId);
      }
      removeTask(taskId);
    },
    [removeTask]
  );

  return {
    tasks,
    isUploading,
    uploadDocument,
    uploadBatch,
    cancelUpload,
    clearCompletedTasks,
  };
}