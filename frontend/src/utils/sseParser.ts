import type { StreamChunk } from '../types/api';

export function parseSSEStream(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  decoder: TextDecoder,
  onChunk: (chunk: StreamChunk) => void
): Promise<void> {
  return new Promise<void>(async (resolve, reject) => {
    let buffer = '';
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          try {
            const data = JSON.parse(line.slice(6)) as StreamChunk;
            if (data.tool_preview && typeof data.tool_preview === 'string') {
              data.tool_preview = {
                tool_name: 'tool',
                status: 'success' as const,
                output: data.tool_preview,
              };
            }
            onChunk(data);
            if (data.done) return resolve();
          } catch {
            continue;
          }
        }
      }
      resolve();
    } catch (error) {
      reject(error);
    }
  });
}
