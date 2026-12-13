/** The backend's fixed answer when nothing in the user's documents matches (first sentence). */
export const NOT_FOUND_PREFIX = "I cannot answer this from your uploaded documents";

export function isNotFoundAnswer(content: string): boolean {
  return content.trim().startsWith(NOT_FOUND_PREFIX);
}
