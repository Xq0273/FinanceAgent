import { useState } from 'react';
import { Modal, Button, Descriptions, Divider, message, Space, Input } from 'antd';
import { CheckOutlined, CloseOutlined, FileTextOutlined, WarningOutlined } from '@ant-design/icons';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useChatStore } from '../../stores/chatStore';
import { chatApi } from '../../api/chat';

const MAX_REWRITE_ATTEMPTS = 3;

export function ApprovalModal() {
  const {
    showApprovalModal,
    draftContent,
    pendingApprovalSessionId,
    hideApproval,
    handleStreamChunk,
    setStreaming,
  } = useChatStore();

  const [isApproving, setIsApproving] = useState(false);
  const [isRejecting, setIsRejecting] = useState(false);
  const [feedback, setFeedback] = useState('');
  const [writerAttempt, setWriterAttempt] = useState(0);

  const handleApprove = async () => {
    if (!pendingApprovalSessionId) return;

    setIsApproving(true);
    setStreaming(true);
    try {
      await chatApi.approve(
        {
          session_id: pendingApprovalSessionId,
          is_approved: true,
          feedback,
        },
        (chunk) => {
          handleStreamChunk(chunk);
        }
      );
      message.success('研报已发布');
      hideApproval();
      setFeedback('');
    } catch (error) {
      console.error('Approval failed:', error);
      message.error('审批失败，请重试');
    } finally {
      setIsApproving(false);
      setStreaming(false);
    }
  };

  const handleReject = async () => {
    if (!pendingApprovalSessionId) return;

    setWriterAttempt((prev) => prev + 1);
    setIsRejecting(true);
    setStreaming(true);
    try {
      await chatApi.approve(
        {
          session_id: pendingApprovalSessionId,
          is_approved: false,
          feedback,
        },
        (chunk) => {
          handleStreamChunk(chunk);
        }
      );
      if (writerAttempt + 1 >= MAX_REWRITE_ATTEMPTS) {
        message.info('已达到最大重写次数，将自动发布');
      } else {
        message.info(`研报已退回，正在重写（${writerAttempt + 1}/${MAX_REWRITE_ATTEMPTS}）`);
      }
      hideApproval();
      setFeedback('');
    } finally {
      setIsRejecting(false);
      setStreaming(false);
    }
  };

  return (
    <Modal
      title={
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-full bg-yellow-500/20 flex items-center justify-center">
            <FileTextOutlined className="text-yellow-400 text-xl" />
          </div>
          <div>
            <div className="font-semibold text-white">研报审批</div>
            <div className="text-xs text-slate-400 font-normal">请审阅以下研报内容</div>
          </div>
        </div>
      }
      open={showApprovalModal}
      onCancel={hideApproval}
      width={800}
      footer={
        <div className="flex justify-between items-center">
          <div className="text-xs text-slate-400">
            <WarningOutlined className="mr-1" />
            请仔细审阅内容后进行操作
          </div>
          <Space>
            <Button
              icon={<CloseOutlined />}
              onClick={handleReject}
              loading={isRejecting}
              danger
              disabled={isApproving}
            >
              拒绝发布
            </Button>
            <Button
              type="primary"
              icon={<CheckOutlined />}
              onClick={handleApprove}
              loading={isApproving}
              disabled={isRejecting}
              className="!bg-emerald-500 hover:!bg-emerald-600 !border-0"
            >
              同意发布
            </Button>
          </Space>
        </div>
      }
      maskClosable={false}
      closable={!isApproving && !isRejecting}
    >
      <div className="max-h-[60vh] overflow-y-auto">
        <Descriptions
          title={
            <span className="text-sm font-medium text-slate-300">研报信息</span>
          }
          bordered
          size="small"
          className="mb-4 bg-slate-800/50 rounded-lg p-2"
        >
          <Descriptions.Item label="会话ID" span={2}>
            <code className="text-xs bg-slate-700 px-2 py-1 rounded text-slate-300">{pendingApprovalSessionId}</code>
          </Descriptions.Item>
          <Descriptions.Item label="状态">
            <span className="flex items-center gap-1 text-yellow-400">
              <span className="w-2 h-2 bg-yellow-400 rounded-full animate-pulse"></span>
              待审批
            </span>
          </Descriptions.Item>
        </Descriptions>

        <div className="mb-4">
          <div className="text-sm font-medium text-slate-300 mb-2">反馈意见（可选）</div>
          <Input.TextArea
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            placeholder={writerAttempt > 0 ? '请说明需要修改的方向...' : '输入对研报的意见...'}
            rows={2}
            className="!bg-slate-800/50 !border-white/10 !text-white !text-sm !rounded-xl"
          />
        </div>

        {writerAttempt > 0 && (
          <div className="text-xs text-yellow-400 mb-3">
            重写次数: {writerAttempt}/{MAX_REWRITE_ATTEMPTS}
          </div>
        )}

        <Divider orientation="left" className="text-slate-300 font-medium border-slate-700">
          研报内容预览
        </Divider>

        <div className="bg-slate-800/50 p-5 rounded-xl border border-slate-700 prose prose-invert prose-sm max-w-none">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{draftContent || '*暂无内容*'}</ReactMarkdown>
        </div>
      </div>
    </Modal>
  );
}
