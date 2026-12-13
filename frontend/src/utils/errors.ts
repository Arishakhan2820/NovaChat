import { ApiError } from "../services/http";

export function formatWait(seconds: number | null): string {
  if (seconds === null) return "a little later";
  if (seconds < 90) return `in ${seconds} seconds`;
  return `in about ${Math.ceil(seconds / 60)} minutes`;
}

export function errorMessage(error: unknown, fallback = "Something went wrong. Please try again."): string {
  return error instanceof ApiError ? error.message : fallback;
}

export function friendlyAskError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "timeout") {
      return "This is taking longer than expected. Your answer may still be saved: open this chat again in a minute.";
    }
    if (error.status === 429) return `You're asking a little too fast. Please try again ${formatWait(error.retryAfterSeconds)}.`;
    return error.message; // the backend explains LLM problems clearly (e.g. "Start llama-server")
  }
  return "Something went wrong. Please try again.";
}

export function friendlyUploadError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 413) return "That file is too large. The limit is 5 MB.";
    if (error.status === 429) return `Too many uploads. Please try again ${formatWait(error.retryAfterSeconds)}.`;
    return error.message;
  }
  return "The upload failed. Please try again.";
}
