import { Spin } from 'antd';
import { LoadingOutlined } from '@ant-design/icons';

interface LoadingSpinnerProps {
  tip?: string;
  size?: 'small' | 'default' | 'large';
}

export function LoadingSpinner({ tip = '加载中...', size = 'default' }: LoadingSpinnerProps) {
  const spinIndicator = (
    <LoadingOutlined
      spin
      className="text-blue-400"
      style={{ fontSize: size === 'small' ? 12 : size === 'large' ? 24 : 16 }}
    />
  );

  return (
    <div className="flex flex-col items-center justify-center gap-4 py-8">
      <Spin indicator={spinIndicator} />
      {tip && <span className="text-slate-400 text-sm">{tip}</span>}
    </div>
  );
}
