import { Table, Button, Tag, Space, Tooltip, Popconfirm, message } from 'antd';
import {
  FileTextOutlined,
  DeleteOutlined,
  DownloadOutlined,
  EyeOutlined,
  ReloadOutlined,
} from '@ant-design/icons';
import { useDocumentStore } from '../../stores/documentStore';
import type { Document } from '../../types/api';

export function DocumentList() {
  const { documents, loading, fetchDocuments, deleteDocument } = useDocumentStore();

  const handleDelete = async (docId: string) => {
    try {
      await deleteDocument(docId);
      message.success('文档删除成功');
    } catch {
      message.error('删除失败，请重试');
    }
  };

  const formatFileSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  const formatDate = (dateString: string) => {
    const date = new Date(dateString);
    return date.toLocaleDateString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const columns = [
    {
      title: '文档名称',
      dataIndex: 'filename',
      key: 'filename',
      render: (filename: string, record: Document) => (
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-blue-500/20 to-purple-500/20 flex items-center justify-center flex-shrink-0">
            <FileTextOutlined className="text-blue-400 text-lg" />
          </div>
          <div className="min-w-0">
            <div className="font-medium text-white truncate max-w-xs">{filename}</div>
            <div className="text-xs text-slate-500">{formatFileSize(record.file_size || 0)}</div>
          </div>
        </div>
      ),
    },
    {
      title: '类型',
      dataIndex: 'file_type',
      key: 'file_type',
      width: 100,
      render: (type: string) => {
        const colorMap: Record<string, string> = {
          pdf: 'red',
          docx: 'blue',
          doc: 'blue',
          txt: 'green',
          md: 'purple',
        };
        return (
          <Tag color={colorMap[type.toLowerCase()] || 'default'} className="rounded-md">
            {type.toUpperCase()}
          </Tag>
        );
      },
    },
    {
      title: '上传时间',
      dataIndex: 'upload_time',
      key: 'upload_time',
      width: 180,
      render: (time: string) => (
        <span className="text-slate-400 text-sm">{formatDate(time)}</span>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => {
        const isSuccess = status === 'completed' || status === 'success';
        return (
          <Tag
            color={isSuccess ? 'success' : 'warning'}
            className="rounded-md"
          >
            {isSuccess ? '已完成' : '处理中'}
          </Tag>
        );
      },
    },
    {
      title: '操作',
      key: 'action',
      width: 150,
      render: (_: unknown, record: Document) => (
        <Space size="small">
          <Tooltip title="查看详情">
            <Button
              type="text"
              size="small"
              icon={<EyeOutlined />}
              className="text-slate-400 hover:text-blue-400"
            />
          </Tooltip>
          <Tooltip title="重新上传">
            <Button
              type="text"
              size="small"
              icon={<ReloadOutlined />}
              className="text-slate-400 hover:text-amber-400"
            />
          </Tooltip>
          <Popconfirm
            title="确定删除此文档？"
            description="删除后无法恢复，相关知识库也将更新"
            onConfirm={() => handleDelete(record.id)}
            okText="确定"
            cancelText="取消"
            okButtonProps={{ danger: true }}
          >
            <Tooltip title="删除">
              <Button
                type="text"
                size="small"
                icon={<DeleteOutlined />}
                className="text-slate-400 hover:text-red-400"
              />
            </Tooltip>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-xl font-bold text-white">文档管理</h2>
          <p className="text-sm text-slate-400 mt-1">
            共 {documents.length} 个文档，已占用{' '}
            {formatFileSize(documents.reduce((acc, doc) => acc + (doc.file_size || 0), 0))}
          </p>
        </div>
        <Button
          type="default"
          icon={<ReloadOutlined />}
          onClick={fetchDocuments}
          loading={loading}
          className="!bg-white/5 !border-white/10 !text-slate-300 hover:!text-white hover:!bg-white/10"
        >
          刷新列表
        </Button>
      </div>

      <Table
        columns={columns}
        dataSource={documents}
        rowKey="id"
        loading={loading}
        pagination={{
          pageSize: 10,
          showSizeChanger: false,
          showTotal: (total) => `共 ${total} 个文档`,
        }}
        className="glass-card"
        onRow={(record) => ({
          className: 'hover:bg-white/5 transition-colors cursor-pointer',
        })}
      />
    </div>
  );
}
