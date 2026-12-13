import { CircleAlert, Upload, X } from "lucide-react";
import { useRef, type ChangeEvent } from "react";
import type { UseDocuments } from "../../hooks/useDocuments";
import { Button } from "../common/Button";

interface UploadButtonProps {
  documents: Pick<UseDocuments, "upload" | "uploading" | "uploadError" | "clearUploadError">;
  variant?: "onNavy" | "primary";
  className?: string;
}

/** Hidden file input + a friendly button. Shows progress and clear error messages. */
export function UploadButton({ documents, variant = "onNavy", className = "" }: UploadButtonProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const { upload, uploading, uploadError, clearUploadError } = documents;

  async function onPick(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // allow picking the same file again later
    if (file) await upload(file);
  }

  return (
    <div className={className}>
      <input ref={inputRef} type="file" accept="application/pdf,.pdf" className="sr-only" tabIndex={-1} aria-label="Choose a PDF file" onChange={onPick} />
      <Button variant={variant} loading={uploading} onClick={() => inputRef.current?.click()} className="w-full">
        {!uploading && <Upload aria-hidden="true" className="h-4 w-4" />}
        {uploading ? "Reading your PDF…" : "Upload PDF"}
      </Button>
      {uploading && <p className="mt-2 text-xs opacity-80">This can take a little while, especially for longer files.</p>}
      {uploadError && (
        <p role="alert" className="mt-2 flex items-start gap-1.5 rounded-xl border border-danger/30 bg-danger/10 px-3 py-2 text-xs font-medium text-danger">
          <CircleAlert aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
          <span className="flex-1">{uploadError}</span>
          <button type="button" onClick={clearUploadError} aria-label="Dismiss message" className="rounded-md p-0.5 hover:bg-danger/15">
            <X aria-hidden="true" className="h-3.5 w-3.5" />
          </button>
        </p>
      )}
    </div>
  );
}
