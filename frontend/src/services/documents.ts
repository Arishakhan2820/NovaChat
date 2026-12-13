import { request } from "./http";
import type { DocumentInfo } from "./types";

const UPLOAD_TIMEOUT_MS = 120_000;

export function listDocuments(): Promise<DocumentInfo[]> {
  return request<DocumentInfo[]>("/documents", { guest: true });
}

export function uploadDocument(file: File): Promise<DocumentInfo> {
  const formData = new FormData();
  formData.append("file", file);
  return request<DocumentInfo>("/documents/upload", { method: "POST", formData, timeoutMs: UPLOAD_TIMEOUT_MS, guest: true });
}

export function deleteDocument(documentId: string): Promise<void> {
  return request<void>(`/documents/${encodeURIComponent(documentId)}`, { method: "DELETE", guest: true });
}
