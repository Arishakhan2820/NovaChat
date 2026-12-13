import { useCallback, useEffect, useState } from "react";
import { deleteDocument, listDocuments, uploadDocument } from "../services/documents";
import type { DocumentInfo } from "../services/types";
import { errorMessage, friendlyUploadError } from "../utils/errors";
import { validatePdf } from "../utils/files";
import type { LoadStatus } from "./useChats";

/** The sidebar's document list, uploads and deletes. */
export function useDocuments() {
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [status, setStatus] = useState<LoadStatus>("loading");
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      setDocuments(await listDocuments());
      setStatus("ready");
    } catch (err) {
      setError(errorMessage(err, "Could not load your documents."));
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const upload = useCallback(async (file: File): Promise<boolean> => {
    setUploadError(null);
    const problem = validatePdf(file);
    if (problem) {
      setUploadError(problem);
      return false;
    }
    setUploading(true);
    try {
      const created = await uploadDocument(file);
      setDocuments((prev) => [created, ...prev]);
      return true;
    } catch (err) {
      setUploadError(friendlyUploadError(err));
      return false;
    } finally {
      setUploading(false);
    }
  }, []);

  const remove = useCallback(async (documentId: string) => {
    await deleteDocument(documentId);
    setDocuments((prev) => prev.filter((d) => d.id !== documentId));
  }, []);

  const clearUploadError = useCallback(() => setUploadError(null), []);

  return { documents, status, error, reload: load, uploading, uploadError, clearUploadError, upload, remove };
}

export type UseDocuments = ReturnType<typeof useDocuments>;
