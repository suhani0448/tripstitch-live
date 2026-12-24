const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export function isValidEmail(email) {
  return EMAIL_REGEX.test(String(email || "").trim());
}

export function evaluatePasswordStrength(password) {
  const value = String(password || "");
  const minLength = value.length >= 8;
  const hasUppercase = /[A-Z]/.test(value);
  const hasNumber = /\d/.test(value);
  const hasSpecial = /[^A-Za-z0-9\s]/.test(value);
  return {
    minLength,
    hasUppercase,
    hasNumber,
    hasSpecial,
    isValid: minLength && hasUppercase && hasNumber && hasSpecial,
  };
}

export function isUnconfirmedEmailError(err) {
  const text = `${err?.code || ""} ${err?.message || ""}`.toLowerCase();
  return text.includes("email not confirmed") || text.includes("email_not_confirmed");
}

export function mapAuthError(err) {
  const raw = String(err?.message || err || "").trim();
  const code = String(err?.code || "").trim().toLowerCase();
  const lower = `${code} ${raw}`.toLowerCase();

  if (!lower.trim()) {
    return "Could not complete authentication. Please try again.";
  }
  if (lower.includes("invalid login credentials") || lower.includes("invalid_credentials")) {
    return "Incorrect email or password. Try again or reset your password.";
  }
  if (isUnconfirmedEmailError(err)) {
    return "Please verify your email address before signing in. Check your inbox or resend the link below.";
  }
  if (
    lower.includes("user already registered") ||
    lower.includes("already been registered") ||
    lower.includes("user_already_exists")
  ) {
    return "An account with this email already exists. Try signing in instead.";
  }
  if (
    lower.includes("over_email_send_rate_limit") ||
    lower.includes("rate limit") ||
    lower.includes("too many requests") ||
    lower.includes("for security purposes, you can only request this")
  ) {
    return "Too many email requests in a short time. Please wait a minute and try again.";
  }
  if (lower.includes("same_password") || lower.includes("new password should be different")) {
    return "Your new password must be different from your current password.";
  }
  if (lower.includes("weak_password") || lower.includes("password should be at least")) {
    return "Please choose a stronger password (8+ characters with a capital letter, number, and special character).";
  }
  if (lower.includes("provider is not enabled") || lower.includes("unsupported provider")) {
    return "Google sign-in is not enabled yet. Please continue with your email and password.";
  }
  if (
    lower.includes("otp_expired") ||
    lower.includes("access_denied") ||
    lower.includes("expired") ||
    lower.includes("invalid token")
  ) {
    return "This sign-in or reset link has expired or was cancelled. Please request a fresh one.";
  }
  if (lower.includes("failed to fetch") || lower.includes("network")) {
    return "Could not reach the authentication server. Check your internet connection and try again.";
  }

  return raw;
}

export function extractAuthUrlError() {
  try {
    const url = new URL(window.location.href);
    const searchError =
      url.searchParams.get("error_description") || url.searchParams.get("error");

    const hashParams = new URLSearchParams(
      window.location.hash ? window.location.hash.replace(/^#/, "") : ""
    );
    const hashError =
      hashParams.get("error_description") || hashParams.get("error");

    const rawError = searchError || hashError;
    if (!rawError) return "";

    ["error", "error_code", "error_description"].forEach((key) => {
      url.searchParams.delete(key);
    });
    const cleanHash = hashError ? "" : url.hash;
    window.history.replaceState(null, "", `${url.pathname}${url.search}${cleanHash}`);

    return mapAuthError(rawError.replace(/\+/g, " "));
  } catch {
    return "";
  }
}