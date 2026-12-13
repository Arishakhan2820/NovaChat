// Mirrors the backend's rules so users get instant feedback (the server is still the authority).

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const MAX_PASSWORD_BYTES = 72; // bcrypt only reads the first 72 bytes

export function validateEmail(email: string): string | null {
  return EMAIL_PATTERN.test(email.trim()) ? null : "Please enter a valid email address.";
}

export function validateNewPassword(password: string): string | null {
  if (password.length < 8) return "Use at least 8 characters.";
  if (new TextEncoder().encode(password).length > MAX_PASSWORD_BYTES) return "That password is too long (72 bytes maximum).";
  if (!/\p{L}/u.test(password)) return "Include at least one letter.";
  if (!/\d/.test(password)) return "Include at least one number.";
  return null;
}
