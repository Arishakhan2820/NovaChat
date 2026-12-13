import { CircleAlert, CircleCheck, FileText, Trash2 } from "lucide-react";
import { useState } from "react";
import type { UseDocuments } from "../../hooks/useDocuments";
import type { DocumentInfo } from "../../services/types";
import { errorMessage } from "../../utils/errors";
import { Button, IconButton } from "../common/Button";
import { ConfirmDialog } from "../common/ConfirmDialog";
import { Skeleton } from "../common/Skeleton";
import { Spinner } from "../common/Spinner";

const STATUS_LABEL = { ready: "Ready", processing: "Processing", failed: "Failed" } as const;

function StatusIcon({ status }: { status: DocumentInfo["status"] }) {
  // Shape + text instead of colour: the palette has no red/green.
  if (status === "ready") return <CircleCheck aria-hidden="true" className="h-4 w-4" />;
  if (status === "failed") return <CircleAlert aria-hidden="true" className="h-4 w-4" />;
  return <Spinner className="h-4 w-4" />;
}

export function DocumentList({ documents }: { documents: UseDocuments }) {
  const [toDelete, setToDelete] = useState<DocumentInfo | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  async function confirmDelete() {
    if (!toDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await documents.remove(toDelete.id);
      setToDelete(null);
    } catch (err) {
      setDeleteError(errorMessage(err, "Could not delete this document."));
    } finally {
      setDeleting(false);
    }
  }

  if (documents.status === "loading") {
    return (
      <div className="space-y-2 px-2" role="status" aria-label="Loading documents">
        {[0, 1].map((i) => (
          <Skeleton key={i} className="h-10 bg-surface-raised" />
        ))}
      </div>
    );
  }

  if (documents.status === "error") {
    return (
      <div role="alert" className="px-3 text-sm text-muted">
        <p className="mb-2 opacity-90">{documents.error}</p>
        <Button variant="onNavy" onClick={() => void documents.reload()} className="px-4 py-1.5">
          Try again
        </Button>
      </div>
    );
  }

  if (documents.documents.length === 0) {
    return <p className="px-4 text-sm leading-6 text-muted">No PDFs yet. Upload one and ask away.</p>;
  }

  return (
    <>
      <ul className="space-y-1 px-2">
        {documents.documents.map((doc) => (
          <li key={doc.id} className="group flex items-center rounded-lg pl-3 text-muted transition hover:bg-surface hover:text-primary">
            <FileText aria-hidden="true" className="h-4 w-4 shrink-0 text-accent" />
            <div className="min-w-0 flex-1 px-2 py-2">
              <p className="truncate text-[0.78rem]" title={doc.filename}>
                {doc.filename}
              </p>
              <p className="flex items-center gap-1 text-[0.68rem] text-muted" title={doc.error_message ?? undefined}>
                <StatusIcon status={doc.status} />
                {STATUS_LABEL[doc.status]}
                {doc.status === "ready" && ` · ${doc.page_count} ${doc.page_count === 1 ? "page" : "pages"}`}
              </p>
            </div>
            <IconButton
              onClick={() => {
                setDeleteError(null);
                setToDelete(doc);
              }}
              aria-label={`Delete document ${doc.filename}`}
              className="mr-1 h-7 w-7 shrink-0 text-muted hover:bg-surface-raised hover:text-danger"
            >
              <Trash2 aria-hidden="true" className="h-4 w-4" />
            </IconButton>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={toDelete !== null}
        title="Delete this PDF?"
        message={`"${toDelete?.filename ?? ""}" will be removed together with everything NovaChat learned from it. Old chats keep their messages.`}
        confirmLabel="Delete PDF"
        busy={deleting}
        error={deleteError}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setToDelete(null)}
      />
    </>
  );
}
