import { request } from "./http";
import type { AskResponse, ChatDetail, ChatListResponse, ChatSummary } from "./types";

/** An answer on a slow, CPU-only local model can take minutes. */
export const ASK_TIMEOUT_MS = 200_000;
const HISTORY_PAGE_SIZE = 200; // the backend maximum (and larger than its default per-chat limit)

export function listChats(): Promise<ChatListResponse> {
  return request<ChatListResponse>("/chats?limit=100", { guest: true });
}

export async function createChat(title?: string): Promise<ChatSummary> {
  const chat = await request<Pick<ChatSummary, "id" | "title" | "created_at" | "updated_at">>("/chats", {
    method: "POST",
    json: title ? { title } : {},
    guest: true,
  });
  return { ...chat, message_count: 0, last_message_at: null };
}

/** The chat with its messages (oldest first). For very long chats only the latest page is loaded. */
export async function getChat(chatId: string): Promise<ChatDetail> {
  const id = encodeURIComponent(chatId);
  const firstPage = await request<ChatDetail>(`/chats/${id}?limit=${HISTORY_PAGE_SIZE}`, { guest: true });
  if (firstPage.message_count <= HISTORY_PAGE_SIZE) return firstPage;
  return request<ChatDetail>(`/chats/${id}?limit=${HISTORY_PAGE_SIZE}&offset=${firstPage.message_count - HISTORY_PAGE_SIZE}`, { guest: true });
}

export function renameChat(chatId: string, title: string): Promise<Pick<ChatSummary, "id" | "title">> {
  return request(`/chats/${encodeURIComponent(chatId)}`, { method: "PATCH", json: { title }, guest: true });
}

export function deleteChat(chatId: string): Promise<void> {
  return request<void>(`/chats/${encodeURIComponent(chatId)}`, { method: "DELETE", guest: true });
}

export function askQuestion(chatId: string, content: string): Promise<AskResponse> {
  return request<AskResponse>(`/chats/${encodeURIComponent(chatId)}/messages`, {
    method: "POST",
    json: { content },
    timeoutMs: ASK_TIMEOUT_MS,
    guest: true,
  });
}
