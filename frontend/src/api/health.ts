export interface HealthStatus {
  status: 'ok' | 'degraded' | 'starting';
  uptime_seconds: number;
  degradation_level: number;
  version: string;
}

export const healthApi = {
  async check(): Promise<HealthStatus> {
    const response = await fetch(`/health`);
    if (!response.ok) {
      return { status: 'starting', uptime_seconds: 0, degradation_level: 0, version: 'unknown' };
    }
    return response.json();
  },
};
