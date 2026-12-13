import { describe, expect, it } from "vitest";
import { ApiError } from "../services/http";
import { isNotFoundAnswer } from "./answers";
import { formatWait, friendlyAskError, friendlyUploadError } from "./errors";
import { MAX_UPLOAD_BYTES, formatBytes, validatePdf } from "./files";
import { validateEmail, validateNewPassword } from "./validation";

function file(name: string, type: string, size = 100): File {
  return new File([new Uint8Array(size)], name, { type });
}

describe("validatePdf", () => {
  it("accepts a normal PDF (and PDFs with a blank MIME type, which some systems send)", () => {
    expect(validatePdf(file("notes.pdf", "application/pdf"))).toBeNull();
    expect(validatePdf(file("Notes.PDF", ""))).toBeNull();
  });

  it("rejects other types, empty files and files over 5 MB", () => {
    expect(validatePdf(file("notes.txt", "text/plain"))).toMatch(/Only PDF/);
    expect(validatePdf(file("notes.pdf", "text/plain"))).toMatch(/Only PDF/);
    expect(validatePdf(file("notes.pdf.exe", "application/pdf"))).toMatch(/Only PDF/);
    expect(validatePdf(file("empty.pdf", "application/pdf", 0))).toMatch(/empty/);
    expect(validatePdf(file("big.pdf", "application/pdf", MAX_UPLOAD_BYTES + 1))).toMatch(/limit is 5\.0 MB/);
    expect(validatePdf(file("edge.pdf", "application/pdf", MAX_UPLOAD_BYTES))).toBeNull();
  });

  it("formats sizes", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
  });
});

describe("validation", () => {
  it("checks emails", () => {
    expect(validateEmail("alice@example.com")).toBeNull();
    expect(validateEmail("alice@")).not.toBeNull();
    expect(validateEmail("")).not.toBeNull();
  });

  it("mirrors the backend password rules", () => {
    expect(validateNewPassword("Str0ngPassw0rd")).toBeNull();
    expect(validateNewPassword("short1")).toMatch(/8 characters/);
    expect(validateNewPassword("onlyletters")).toMatch(/number/);
    expect(validateNewPassword("12345678")).toMatch(/letter/);
    expect(validateNewPassword("a1".repeat(40))).toMatch(/72 bytes/);
  });
});

describe("messages", () => {
  it("recognises the backend's not-found answer", () => {
    expect(isNotFoundAnswer("I cannot answer this from your uploaded documents. I could not find relevant information in them.")).toBe(true);
    expect(isNotFoundAnswer("  I cannot answer this from your uploaded documents.")).toBe(true);
    expect(isNotFoundAnswer("Most solar panels last about 25 years.")).toBe(false);
  });

  it("words waiting times", () => {
    expect(formatWait(null)).toBe("a little later");
    expect(formatWait(40)).toBe("in 40 seconds");
    expect(formatWait(600)).toBe("in about 10 minutes");
  });

  it("explains ask errors", () => {
    expect(friendlyAskError(new ApiError("x", 0, "timeout"))).toMatch(/longer than expected/);
    expect(friendlyAskError(new ApiError("slow", 429, "http", 30))).toMatch(/in 30 seconds/);
    expect(friendlyAskError(new ApiError("Cannot reach the local LLM server. Start llama-server", 503))).toMatch(/llama-server/);
    expect(friendlyAskError(new Error("boom"))).toBe("Something went wrong. Please try again.");
  });

  it("explains upload errors", () => {
    expect(friendlyUploadError(new ApiError("x", 413))).toMatch(/5 MB/);
    expect(friendlyUploadError(new ApiError("The PDF has no extractable text. It may be a scanned document", 422))).toMatch(/scanned/);
    expect(friendlyUploadError(new ApiError("x", 429, "http", 3600))).toMatch(/about 60 minutes/);
  });
});
