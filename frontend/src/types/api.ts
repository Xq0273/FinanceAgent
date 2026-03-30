export interface ChatMessage {
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp?: string;
}

export interface ChatRequest {
  query: string;
  session_id?: string;
  user_id?: string | null;
  stream?: boolean;
}

export interface ApprovalRequest {
  session_id: string;
  is_approved: boolean;
}

export interface ChatResponse {
  status: 'completed' | 'requires_approval' | 'error';
  session_id: string;
  answer?: string;
  message?: string;
  draft_content?: string;
  sources?: Source[];
}

export interface StreamChunk {
  content?: string;
  agent_status?: string;
  status?: string;
  draft_content?: string;
  done?: boolean;
  error?: string;
  cached?: boolean;
}

export interface Source {
  file_name?: string;
  page?: string;
  content?: string;
  score?: number;
}

export interface SessionInfo {
  session_id: string;
  user_id?: string;
  message_count: number;
  created_at: string;
  last_active_at: string;
}

export interface ChatHistoryItem {
  session_id: string;
  query: string;
  answer: string;
  timestamp: string;
}

export interface Document {
  id: string;
  filename: string;
  file_type: string;
  file_size: number;
  upload_time: string;
  status: string;
}
