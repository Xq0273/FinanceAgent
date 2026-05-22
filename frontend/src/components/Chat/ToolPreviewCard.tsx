import {
  FileSearchOutlined,
  BarChartOutlined,
  FundOutlined,
  GlobalOutlined,
  LoadingOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
} from '@ant-design/icons';
import type { ToolPreview } from '../../types/api';

interface ToolPreviewCardProps {
  preview: ToolPreview;
}

const toolConfig: Record<string, { icon: typeof FileSearchOutlined; label: string; color: string }> = {
  search_reports: { icon: FileSearchOutlined, label: '搜索报告', color: 'text-blue-400' },
  calculate_metrics: { icon: BarChartOutlined, label: '计算指标', color: 'text-emerald-400' },
  industry_benchmark: { icon: FundOutlined, label: '行业对标', color: 'text-purple-400' },
  web_search: { icon: GlobalOutlined, label: '联网搜索', color: 'text-cyan-400' },
};

export function ToolPreviewCard({ preview }: ToolPreviewCardProps) {
  const config = toolConfig[preview.tool_name] || {
    icon: BarChartOutlined,
    label: preview.tool_name,
    color: 'text-slate-400',
  };
  const Icon = config.icon;

  const statusIcon = () => {
    switch (preview.status) {
      case 'running':
        return <LoadingOutlined className="text-blue-400 animate-spin" />;
      case 'success':
        return <CheckCircleOutlined className="text-emerald-400" />;
      case 'error':
        return <CloseCircleOutlined className="text-red-400" />;
    }
  };

  return (
    <div className="flex gap-3 p-3 rounded-xl bg-white/5 border border-white/10 animate-fadeIn">
      <div className={`w-9 h-9 rounded-lg bg-white/10 flex items-center justify-center flex-shrink-0 ${config.color}`}>
        <Icon className="text-base" />
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-1">
          <span className="text-sm font-medium text-white">{config.label}</span>
          {statusIcon()}
        </div>
        {preview.input && (
          <div className="text-xs text-slate-400 truncate">{preview.input}</div>
        )}
        {preview.output && preview.status === 'success' && (
          <div className="text-xs text-slate-300 mt-0.5 line-clamp-2">{preview.output}</div>
        )}
        {preview.duration !== undefined && (
          <div className="text-xs text-slate-500 mt-0.5">{preview.duration}ms</div>
        )}
      </div>
    </div>
  );
}
