import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/documents";
import { ApiError } from "../services/http";
import type { DocumentInfo } from "../services/types";
import { useDocuments } from "./useDocuments";

vi.mock("../services/documents");

const DOC: DocumentInfo = {
  id: "d1", filename: "solar.pdf", file_size_bytes: 1000, page_count: 1, chunk_count: 1,
  status: "ready", error_message: null, created_at: "2026-01-01T00:00:00Z",
};

beforeEach(() => {
  vi.mocked(api.listDocuments).mockResolvedValue([]);
});

describe("useDocuments", () => {
  it("rejects a non-PDF without calling the server", async () => {
    const { result } = renderHook(() => useDocuments());
    await waitFor(() => expect(result.current.status).toBe("ready"));

    let ok = true;
    await act(async () => {
      ok = await result.current.upload(new File(["x"], "notes.txt", { type: "text/plain" }));
    });

    expect(ok).toBe(false);
    expect(api.uploadDocument).not.toHaveBeenCalled();
    expect(result.current.uploadError).toMatch(/Only PDF/);
  });

  it("adds a successfully uploaded document to the top of the list", async () => {
    vi.mocked(api.uploadDocument).mockResolvedValue(DOC);
    const { result } = renderHook(() => useDocuments());
    await waitFor(() => expect(result.current.status).toBe("ready"));

    await act(async () => {
      await result.current.upload(new File(["%PDF"], "solar.pdf", { type: "application/pdf" }));
    });

    expect(result.current.documents).toEqual([DOC]);
    expect(result.current.uploadError).toBeNull();
  });

  it("explains a server rejection (for example a scanned PDF)", async () => {
    vi.mocked(api.uploadDocument).mockImplementation(async () => { throw new ApiError("The PDF has no extractable text. It may be a scanned document", 422); });
    const { result } = renderHook(() => useDocuments());
    await waitFor(() => expect(result.current.status).toBe("ready"));

    await act(async () => {
      await result.current.upload(new File(["%PDF"], "scan.pdf", { type: "application/pdf" }));
    });

    expect(result.current.uploadError).toMatch(/scanned/);
    expect(result.current.documents).toEqual([]);
    expect(result.current.uploading).toBe(false);
  });

  it("removes a deleted document from the list", async () => {
    vi.mocked(api.listDocuments).mockResolvedValue([DOC]);
    vi.mocked(api.deleteDocument).mockResolvedValue(undefined);
    const { result } = renderHook(() => useDocuments());
    await waitFor(() => expect(result.current.documents).toHaveLength(1));

    await act(async () => {
      await result.current.remove("d1");
    });

    expect(api.deleteDocument).toHaveBeenCalledWith("d1");
    expect(result.current.documents).toEqual([]);
  });
});
