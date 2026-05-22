import { WarningOutlined, SyncOutlined } from '@ant-design/icons';
import { useHealthCheck } from '../../hooks/useHealthCheck';

export function DegradationBanner() {
  const health = useHealthCheck();

  if (!health || health.status === 'ok') return null;

  const config = {
    degraded: {
      icon: <WarningOutlined className="text-yellow-400" />,
      text: '系统运行在降级模式，部分功能可能受限',
      bg: 'bg-yellow-500/10 border-yellow-500/30 text-yellow-300',
    },
    starting: {
      icon: <SyncOutlined className="text-blue-400 animate-spin" />,
      text: '系统正在启动中，请稍候...',
      bg: 'bg-blue-500/10 border-blue-500/30 text-blue-300',
    },
  };

  const c = config[health.status] || config.degraded;

  return (
    <div className={`${c.bg} border-b px-4 py-2 text-sm flex items-center justify-center gap-2`}>
      {c.icon}
      <span>{c.text}</span>
      {health.status === 'degraded' && (
        <span className="text-xs opacity-70">(降级等级: {health.degradation_level})</span>
      )}
    </div>
  );
}
