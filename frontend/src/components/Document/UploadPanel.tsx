import { useState, useCallback } from 'react';
import { Upload, Button, message } from 'antd';
import {
  CloudUploadOutlined,
  FileOutlined,
  CheckCircleOutlined,
  CloseOutlined,
  LoadingOutlined,
  CloseCircleOutlined,
} from '@ant-design/icons';
import type { UploadProps } from 'antd';
import { useDocumentStore } from '../../stores/documentStore';

interface UploadPanelProps {
  indexName?: string;
}

const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.doc', '.txt', '.md'];
const MAX_SIZE = 50 * 1024 * 1024;

interface FileEntry {
  file: File;
  uploadProgress: number;
  status: 'queued' | 'uploading' | 'submitted';
}

export function UploadPanel({ indexName }: UploadPanelProps) {
  const [queue, setQueue] = useState<FileEntry[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const { uploadSingle, uploadBatch, uploadTasks } = useDocumentStore();

  const isValidFile = (file: File) => {
    const ext = file.name.substring(file.name.lastIndexOf('.')).toLowerCase();
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      message.error(`${file.name}: 不支持的文件类型`);
      return false;
    }
    if (file.size > MAX_SIZE) {
      message.error(`${file.name}: 文件大小不能超过 50MB`);
      return false;
    }
    return true;
  };

  const beforeUpload: UploadProps['beforeUpload'] = (file) => {
    if (!isValidFile(file)) return false;
    setQueue((prev) => {
      if (prev.some((e) => e.file.name === file.name && e.file.size === file.size)) {
        return prev;
      }
      return [...prev, { file, uploadProgress: 0, status: 'queued' }];
    });
    return false;
  };

  const removeFromQueue = (index: number) => {
    setQueue((prev) => prev.filter((_, i) => i !== index));
  };

  const handleUpload = useCallback(async () => {
    if (queue.length === 0) return;
    setSubmitting(true);

    setQueue((prev) =>
      prev.map((e) => ({ ...e, status: 'uploading' as const }))
    );

    try {
      if (queue.length === 1) {
        const entry = queue[0];
        await uploadSingle(entry.file, indexName);
        setQueue([]);
        message.success(`${entry.file.name} 提交成功`);
      } else {
        const files = queue.map((e) => e.file);
        await uploadBatch(files, indexName);
        setQueue([]);
        message.success(`${files.length} 个文件已提交处理`);
      }
    } catch (e) {
      message.error('上传失败，请重试');
    } finally {
      setSubmitting(false);
    }
  }, [queue, indexName, uploadSingle, uploadBatch]);

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  const taskStatusMap = new Map(uploadTasks.map((t) => [t.fileName, t]));

  return (
    <div className="glass-card p-8">
      <Upload.Dragger
        name="file"
        multiple
        showUploadList={false}
        beforeUpload={beforeUpload}
        accept=".pdf,.docx,.doc,.txt,.md"
        className="!bg-transparent !border-dashed !border-white/20 hover:!border-blue-400/50 rounded-2xl"
      >
        <div className="py-8">
          <div className="w-16 h-16 mx-auto mb-4 rounded-2xl bg-gradient-to-br from-blue-500/20 to-purple-500/20 flex items-center justify-center">
            <CloudUploadOutlined className="text-3xl text-blue-400" />
          </div>
          <p className="text-lg font-medium text-white mb-2">拖拽文件到此处上传</p>
          <p className="text-sm text-slate-400 mb-4">或点击选择文件</p>
          <div className="flex flex-wrap justify-center gap-2">
            {['PDF', 'Word', 'TXT', 'Markdown'].map((type) => (
              <span
                key={type}
                className="px-2.5 py-1 rounded-md bg-white/5 text-xs text-slate-400 border border-white/5"
              >
                {type}
              </span>
            ))}
          </div>
          <p className="text-xs text-slate-500 mt-4">单个文件最大 50MB</p>
        </div>
      </Upload.Dragger>

      {queue.length > 0 && (
        <div className="mt-6 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-sm text-slate-400">
              已选择 {queue.length} 个文件
            </span>
            <Button
              type="primary"
              size="small"
              loading={submitting}
              disabled={submitting}
              onClick={handleUpload}
              className="!bg-blue-600 hover:!bg-blue-500"
            >
              {submitting ? '上传中...' : '开始上传'}
            </Button>
          </div>

          {queue.map((entry, i) => {
            const task = taskStatusMap.get(entry.file.name);
            return (
              <div
                key={`${entry.file.name}-${entry.file.size}`}
                className="flex items-center gap-4 p-4 rounded-xl bg-white/5 border border-white/10"
              >
                <div className="w-10 h-10 rounded-lg bg-blue-500/20 flex items-center justify-center flex-shrink-0">
                  <FileOutlined className="text-blue-400" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex justify-between items-center mb-2">
                    <span className="text-sm text-white truncate">
                      {entry.file.name}
                    </span>
                    <span className="text-xs text-slate-400 flex-shrink-0 ml-2">
                      {formatSize(entry.file.size)}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    {entry.status === 'queued' && (
                      <span className="text-xs text-slate-500">等待上传</span>
                    )}
                    {entry.status === 'uploading' && (
                      <span className="text-xs text-blue-400 flex items-center gap-1">
                        <LoadingOutlined /> 上传中...
                      </span>
                    )}
                    {entry.status === 'submitted' && task && (
                      <>
                        {task.status === 'PENDING' && (
                          <span className="text-xs text-slate-400 flex items-center gap-1">
                            <LoadingOutlined /> 等待处理
                          </span>
                        )}
                        {task.status === 'PROCESSING' && (
                          <span className="text-xs text-blue-400 flex items-center gap-1">
                            <LoadingOutlined /> 处理中
                          </span>
                        )}
                        {task.status === 'COMPLETED' && (
                          <span className="text-xs text-emerald-400 flex items-center gap-1">
                            <CheckCircleOutlined /> 完成
                            {task.insertedCount != null && ` (${task.insertedCount} 条)`}
                          </span>
                        )}
                        {task.status === 'FAILED' && (
                          <span className="text-xs text-red-400 flex items-center gap-1">
                            <CloseCircleOutlined /> 失败
                            {task.errorMessage && `: ${task.errorMessage}`}
                          </span>
                        )}
                      </>
                    )}
                  </div>
                </div>
                {entry.status === 'queued' && !submitting && (
                  <button
                    onClick={() => removeFromQueue(i)}
                    className="text-slate-500 hover:text-red-400 transition-colors flex-shrink-0"
                  >
                    <CloseOutlined />
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
