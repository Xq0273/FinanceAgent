import { useEffect } from 'react';
import { Table, Tag, Button } from 'antd';
import {
  LoadingOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ClockCircleOutlined,
  DeleteOutlined,
} from '@ant-design/icons';
import { useDocumentStore } from '../../stores/documentStore';
import { documentApi } from '../../api/document';
import type { UploadTask } from '../../types/document';

const STATUS_MAP: Record<string, { color: string; icon: React.ReactNode; label: string }> = {
  PENDING: { color: 'default', icon: <ClockCircleOutlined />, label: '等待中' },
  PROCESSING: { color: 'processing', icon: <LoadingOutlined />, label: '处理中' },
  COMPLETED: { color: 'success', icon: <CheckCircleOutlined />, label: '已完成' },
  FAILED: { color: 'error', icon: <CloseCircleOutlined />, label: '失败' },
};

function formatTime(ts: number) {
  const d = new Date(ts);
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function elapsed(ts: number) {
  const sec = Math.floor((Date.now() - ts) / 1000);
  if (sec < 60) return `${sec}s`;
  return `${Math.floor(sec / 60)}m${sec % 60}s`;
}

export function TaskStatusPanel() {
  const { uploadTasks, updateTaskStatus, clearCompleted } = useDocumentStore();
  useEffect(() => {
    const active = uploadTasks.filter(
      (t) => t.status === 'PENDING' || t.status === 'PROCESSING'
    );
    if (active.length === 0) return;

    const timer = setInterval(async () => {
      const current = useDocumentStore.getState().uploadTasks;
      const pending = current.filter(
        (t) => t.status === 'PENDING' || t.status === 'PROCESSING'
      );
      if (pending.length === 0) {
        clearInterval(timer);
        return;
      }
      for (const task of pending) {
        try {
          const result = await documentApi.getTaskStatus(task.taskId);
          useDocumentStore.getState().updateTaskStatus(task.taskId, {
            status: result.status.toUpperCase() as UploadTask['status'],
            insertedCount: result.inserted_count,
            errorMessage: result.error_message,
          });
        } catch {
          // retry next tick
        }
      }
    }, 3000);

    return () => clearInterval(timer);
  }, [uploadTasks.length]);

  if (uploadTasks.length === 0) return null;

  const columns = [
    {
      title: '文件名',
      dataIndex: 'fileName',
      key: 'fileName',
      render: (name: string) => (
        <span className="text-white text-sm">{name}</span>
      ),
    },
    {
      title: '任务 ID',
      dataIndex: 'taskId',
      key: 'taskId',
      width: 140,
      render: (id: string) => (
        <span className="text-xs text-slate-500 font-mono">{id}</span>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 120,
      render: (status: string) => {
        const s = STATUS_MAP[status] || STATUS_MAP.PENDING;
        return (
          <Tag color={s.color} icon={s.icon} className="rounded-md">
            {s.label}
          </Tag>
        );
      },
    },
    {
      title: '结果',
      key: 'result',
      width: 160,
      render: (_: unknown, record: UploadTask) => {
        if (record.status === 'COMPLETED' && record.insertedCount != null) {
          return <span className="text-xs text-emerald-400">入库 {record.insertedCount} 条</span>;
        }
        if (record.status === 'FAILED' && record.errorMessage) {
          return <span className="text-xs text-red-400">{record.errorMessage}</span>;
        }
        return <span className="text-xs text-slate-500">{elapsed(record.startTime)}</span>;
      },
    },
    {
      title: '时间',
      dataIndex: 'startTime',
      key: 'startTime',
      width: 100,
      render: (ts: number) => (
        <span className="text-xs text-slate-500">{formatTime(ts)}</span>
      ),
    },
    {
      title: '操作',
      key: 'action',
      width: 80,
      render: (_: unknown, record: UploadTask) =>
        record.status === 'COMPLETED' || record.status === 'FAILED' ? (
          <Button
            type="text"
            size="small"
            icon={<DeleteOutlined />}
            className="text-slate-500 hover:text-red-400"
            onClick={() => updateTaskStatus(record.taskId, { status: 'COMPLETED' })}
          />
        ) : null,
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-xl font-bold text-white">上传任务</h2>
          <p className="text-sm text-slate-400 mt-1">
            共 {uploadTasks.length} 个任务
          </p>
        </div>
        <Button
          size="small"
          className="!bg-white/5 !border-white/10 !text-slate-300 hover:!text-white"
          onClick={clearCompleted}
        >
          清除已完成
        </Button>
      </div>

      <Table
        columns={columns}
        dataSource={uploadTasks}
        rowKey="taskId"
        pagination={{ pageSize: 10, showSizeChanger: false }}
        className="glass-card"
        size="small"
      />
    </div>
  );
}
