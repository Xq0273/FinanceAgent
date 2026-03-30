import { Progress } from 'antd';
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  ClockCircleOutlined,
  SyncOutlined,
} from '@ant-design/icons';
import type { UploadTask } from '../../types/document';

interface TaskProgressProps {
  task: UploadTask;
}

export function TaskProgress({ task }: TaskProgressProps) {
  const getStatusIcon = () => {
    switch (task.status) {
      case 'COMPLETED':
        return <CheckCircleOutlined className="text-green-500" />;
      case 'FAILED':
        return <CloseCircleOutlined className="text-red-500" />;
      case 'PROCESSING':
        return <SyncOutlined className="text-blue-500 animate-spin" />;
      default:
        return <ClockCircleOutlined className="text-gray-400" />;
    }
  };

  const getStatusText = () => {
    switch (task.status) {
      case 'COMPLETED':
        return `已完成，导入 ${task.insertedCount || 0} 条记录`;
      case 'FAILED':
        return task.errorMessage || '处理失败';
      case 'PROCESSING':
        return `处理中 (${task.progress}%)`;
      default:
        return '等待处理';
    }
  };

  const getProgressValue = () => {
    if (task.status === 'COMPLETED') return 100;
    if (task.status === 'FAILED') return 100;
    return task.progress;
  };

  const getProgressStrokeColor = () => {
    switch (task.status) {
      case 'COMPLETED':
        return '#52c41a';
      case 'FAILED':
        return '#ff4d4f';
      default:
        return '#1890ff';
    }
  };

  return (
    <div className="bg-white rounded-lg border border-gray-200 p-4 mb-3">
      <div className="flex items-center gap-3 mb-2">
        {getStatusIcon()}
        <span className="flex-1 truncate text-sm font-medium text-gray-700">
          {task.fileName}
        </span>
      </div>

      <Progress
        percent={getProgressValue()}
        status={
          task.status === 'FAILED'
            ? 'exception'
            : task.status === 'COMPLETED'
            ? 'success'
            : 'active'
        }
        strokeColor={getProgressStrokeColor()}
        showInfo={false}
        size="small"
      />

      <div className="flex justify-between items-center mt-2">
        <span className="text-xs text-gray-500">{getStatusText()}</span>
        {task.indexName && (
          <span className="text-xs text-gray-400">
            索引: {task.indexName}
          </span>
        )}
      </div>
    </div>
  );
}