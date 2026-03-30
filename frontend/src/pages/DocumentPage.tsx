import { useState, useEffect } from 'react';
import { UploadPanel } from '../components/Document/UploadPanel';
import { DocumentList } from '../components/Document/DocumentList';
import { Input } from 'antd';
import { SearchOutlined } from '@ant-design/icons';
import { useDocumentStore } from '../stores/documentStore';

export function DocumentPage() {
  const [indexName, setIndexName] = useState('');
  const { fetchDocuments } = useDocumentStore();

  useEffect(() => {
    fetchDocuments();
  }, [fetchDocuments]);

  return (
    <div className="h-full overflow-y-auto p-6 bg-slate-900/50">
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex justify-between items-center">
          <h1 className="text-2xl font-semibold text-white">文档管理</h1>
          <div className="flex gap-2">
            <Input
              placeholder="索引名称 (可选)"
              value={indexName}
              onChange={(e) => setIndexName(e.target.value)}
              prefix={<SearchOutlined />}
              className="w-48 !bg-white/5 !border-white/10 !text-white"
              allowClear
            />
          </div>
        </div>

        <UploadPanel indexName={indexName} />

        <DocumentList />
      </div>
    </div>
  );
}
