// Shapes returned by the NovaChat backend (see docs/DESIGN.md, section 5).

export interface User {
  id: string;
  email: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface GuestSessionResponse {
  guest_session_id: string;
  expires_in: number;
}

export interface Source {
  ref: number; // the [n] used in the answer text
  document_id: string;
  document_name: string;
  page_number: number;
  chunk_index: number;
  snippet: string;
  relevance: number; // 0..1, higher = closer match
}

export type Role = "user" | "assistant";

export interface Message {
  id: string;
  role: Role;
  content: string;
  sources: Source[];
  created_at: string;
}

export interface ChatSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
  last_message_at: string | null;
}

export interface ChatListResponse {
  items: ChatSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface ChatDetail {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
  limit: number;
  offset: number;
  messages: Message[];
}

export interface AskResponse {
  chat_id: string;
  chat_title: string;
  found_in_documents: boolean;
  user_message: Message;
  assistant_message: Message;
}

export type DocumentStatus = "processing" | "ready" | "failed";

export interface DocumentInfo {
  id: string;
  filename: string;
  file_size_bytes: number;
  page_count: number;
  chunk_count: number;
  status: DocumentStatus;
  error_message: string | null;
  created_at: string;
}
