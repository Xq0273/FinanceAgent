import { useState, useCallback } from 'react';
import { Upload, Progress, message } from 'antd';
import { CloudUploadOutlined, FileOutlined, CheckCircleOutlined } from '@ant-design/icons';
import type { UploadProps } from 'antd';
import { useDocumentStore } from '../../stores/documentStore';

interface UploadPanelProps {
  indexName?: string;
}

export function UploadPanel({ indexName }: UploadPanelProps) {
  const [uploadProgress, setUploadProgress] = useState<Record<string, number>>({});
  const [uploadingFiles, setUploadingFiles] = useState<Set<string>>(new Set());
  const { uploadDocument, fetchDocuments } = useDocumentStore();

  const handleUpload = useCallback(
    async (file: File) => {
      const allowedTypes = [
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/msword',
        'text/plain',
        'text/markdown',
      ];

      const allowedExtensions = ['.pdf', '.docx', '.doc', '.txt', '.md'];
      const fileExtension = file.name.substring(file.name.lastIndexOf('.')).toLowerCase();

      if (!allowedTypes.includes(file.type) && !allowedExtensions.includes(fileExtension)) {
        message.error('不支持的文件类型，请上传 PDF、Word、TXT 或 Markdown 文件');
        return false;
      }

      const maxSize = 50 * 1024 * 1024;
      if (file.size > maxSize) {
        message.error('文件大小不能超过 50MB');
        return false;
      }

      setUploadingFiles((prev) => new Set(prev).add(file.name));
      setUploadProgress((prev) => ({ ...prev, [file.name]: 0 }));

      const progressInterval = setInterval(() => {
        setUploadProgress((prev) => {
          const current = prev[file.name] || 0;
          if (current < 90) {
            return { ...prev, [file.name]: current + Math.random() * 15 };
          }
          return prev;
        });
      }, 200);

      try {
        await uploadDocument(file, indexName);
        clearInterval(progressInterval);
        setUploadProgress((prev) => ({ ...prev, [file.name]: 100 }));
        message.success(`${file.name} 上传成功`);

        setTimeout(() => {
          setUploadingFiles((prev) => {
            const next = new Set(prev);
            next.delete(file.name);
            return next;
          });
          setUploadProgress((prev) => {
            const next = { ...prev };
            delete next[file.name];
            return next;
          });
          fetchDocuments();
        }, 500);
      } catch {
        clearInterval(progressInterval);
        message.error(`${file.name} 上传失败`);
        setUploadingFiles((prev) => {
          const next = new Set(prev);
          next.delete(file.name);
          return next;
        });
        setUploadProgress((prev) => {
          const next = { ...prev };
          delete next[file.name];
          return next;
        });
      }

      return false;
    },
    [uploadDocument, fetchDocuments, indexName]
  );

  const uploadProps: UploadProps = {
    name: 'file',
    multiple: true,
    showUploadList: false,
    beforeUpload: handleUpload,
    accept: '.pdf,.docx,.doc,.txt,.md',
  };

  return (
    <div className="glass-card p-8">
      <Upload.Dragger {...uploadProps} className="!bg-transparent !border-dashed !border-white/20 hover:!border-blue-400/50 rounded-2xl">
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

      {uploadingFiles.size > 0 && (
        <div className="mt-6 space-y-3">
          {Array.from(uploadingFiles).map((fileName) => (
            <div
              key={fileName}
              className="flex items-center gap-4 p-4 rounded-xl bg-white/5 border border-white/10"
            >
              <div className="w-10 h-10 rounded-lg bg-blue-500/20 flex items-center justify-center flex-shrink-0">
                <FileOutlined className="text-blue-400" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex justify-between items-center mb-2">
                  <span className="text-sm text-white truncate">{fileName}</span>
                  <span className="text-xs text-slate-400">
                    {uploadProgress[fileName] === 100 ? (
                      <span className="text-emerald-400 flex items-center gap-1">
                        <CheckCircleOutlined /> 完成
                      </span>
                    ) : (
                      `${Math.round(uploadProgress[fileName] || 0)}%`
                    )}
                  </span>
                </div>
                <Progress
                  percent={uploadProgress[fileName] || 0}
                  showInfo={false}
                  strokeColor={{
                    '0%': '#3b82f6',
                    '100%': '#8b5cf6',
                  }}
                  trailColor="rgba(255,255,255,0.1)"
                  className="mb-0"
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
