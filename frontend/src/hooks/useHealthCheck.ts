import { useState, useEffect, useRef } from 'react';
import { healthApi, type HealthStatus } from '../api/health';

const POLL_INTERVAL = 30000;

export function useHealthCheck() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    const check = async () => {
      try {
        const result = await healthApi.check();
        setHealth(result);
      } catch {
        setHealth({ status: 'starting', uptime_seconds: 0, degradation_level: 0, version: 'unknown' });
      }
    };

    const initial = setTimeout(check, 2000);
    intervalRef.current = setInterval(check, POLL_INTERVAL);

    return () => {
      clearTimeout(initial);
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, []);

  return health;
}
