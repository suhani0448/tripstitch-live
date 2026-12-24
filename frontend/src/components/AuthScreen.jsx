import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Clock,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Lock,
  Mail,
  MailCheck,
  Plane,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  TrainFront,
} from "lucide-react";
import { GOOGLE_AUTH_ENABLED, supabase } from "../lib/supabase";
import {
  evaluatePasswordStrength,
  isUnconfirmedEmailError,
  isValidEmail,
  mapAuthError,
} from "../lib/authHelpers";
import { ThemeToggle, TripStitchMark } from "./BrandMark";

const RESEND_COOLDOWN_SECS = 60;

function GoogleMark() {
  return (
    <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.3h6.44a5.5 5.5 0 0 1-2.39 3.61v3h3.87c2.26-2.08 3.57-5.15 3.57-8.64Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.07 7.93-2.91l-3.87-3c-1.07.72-2.44 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.94H1.28v3.1A12 12 0 0 0 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.3a7.2 7.2 0 0 1 0-4.6V6.6H1.28a12 12 0 0 0 0 10.8l4-3.1Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.28 6.6l4 3.1c.95-2.83 3.6-4.95 6.72-4.95Z"
      />
    </svg>
  );
}

function PasswordRules({ strength }) {
  const rules = [
    { ok: strength.minLength, label: "8+ characters" },
    { ok: strength.hasUppercase, label: "At least 1 capital letter" },
    { ok: strength.hasNumber, label: "At least 1 number" },
    { ok: strength.hasSpecial, label: "At least 1 special character" },
  ];

  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {rules.map((rule) => (
        <span
          key={rule.label}
          className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium transition ${
            rule.ok
              ? "border-safe/35 bg-safe-tint text-safe"
              : "border-line bg-canvas text-muted"
          }`}
        >
          <Check className={`h-3 w-3 ${rule.ok ? "opacity-100" : "opacity-35"}`} />
          {rule.label}
        </span>
      ))}
    </div>
  );
}

export default function AuthScreen({
  initialMode = "signin",
  contextMessage = "",
  initialError = "",
  onBackToHome,
  onClearInitialError,
  onPasswordResetComplete,
  onCancelRecovery,
}) {
  const [mode, setMode] = useState(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [pendingEmail, setPendingEmail] = useState("");
  const [forgotEmailSent, setForgotEmailSent] = useState(false);
  const [resendCooldown, setResendCooldown] = useState(0);
  const [canResendUnconfirmed, setCanResendUnconfirmed] = useState(false);

  const [loading, setLoading] = useState(false);
  const [oauthLoading, setOauthLoading] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState(initialError || "");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    setMode(initialMode);
    setPassword("");
    setConfirmPassword("");
    setShowPassword(false);
    setShowConfirmPassword(false);
    setForgotEmailSent(false);
    setCanResendUnconfirmed(false);
    setNotice("");
    setError(initialError || "");
  }, [initialMode, initialError]);

  useEffect(() => {
    if (resendCooldown <= 0) return undefined;
    const timer = window.setInterval(() => {
      setResendCooldown((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [resendCooldown]);

  const passwordStrength = evaluatePasswordStrength(password);
  const busy = loading || oauthLoading || resending;

  function switchMode(nextMode) {
    setMode(nextMode);
    setError("");
    setNotice("");
    setPassword("");
    setConfirmPassword("");
    setShowPassword(false);
    setShowConfirmPassword(false);
    setForgotEmailSent(false);
    setCanResendUnconfirmed(false);
    if (onClearInitialError) onClearInitialError();
  }

  async function handleGoogleAuth() {
    setError("");
    setNotice("");
    setOauthLoading(true);
    try {
      const { error: oauthError } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: {
          redirectTo: window.location.origin,
        },
      });
      if (oauthError) throw oauthError;
    } catch (err) {
      setError(mapAuthError(err));
      setOauthLoading(false);
    }
  }

  async function handleResendVerification(targetEmail) {
    const cleanEmail = String(targetEmail || pendingEmail || email).trim();
    if (!isValidEmail(cleanEmail) || resendCooldown > 0) return;

    setResending(true);
    setError("");
    setNotice("");
    try {
      const { error: resendError } = await supabase.auth.resend({
        type: "signup",
        email: cleanEmail,
        options: {
          emailRedirectTo: window.location.origin,
        },
      });
      if (resendError) throw resendError;
      setPendingEmail(cleanEmail);
      setResendCooldown(RESEND_COOLDOWN_SECS);
      setCanResendUnconfirmed(false);
      setNotice(`Fresh verification email sent to ${cleanEmail}. Check your inbox and spam folder.`);
      if (mode !== "verify-email") {
        setMode("verify-email");
      }
    } catch (err) {
      setError(mapAuthError(err));
    } finally {
      setResending(false);
    }
  }

  async function handleSendResetEmail(targetEmail) {
    const cleanEmail = String(targetEmail || email).trim();
    if (!isValidEmail(cleanEmail)) {
      setError("Please enter a valid email address.");
      return;
    }
    setLoading(true);
    setError("");
    setNotice("");
    try {
      const { error: resetError } = await supabase.auth.resetPasswordForEmail(
        cleanEmail,
        {
          redirectTo: window.location.origin,
        }
      );
      if (resetError) throw resetError;
      setPendingEmail(cleanEmail);
      setForgotEmailSent(true);
      setResendCooldown(RESEND_COOLDOWN_SECS);
      setNotice(
        `If an account exists for ${cleanEmail}, we sent a password reset link. Check your inbox and spam folder.`
      );
    } catch (err) {
      setError(mapAuthError(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    setCanResendUnconfirmed(false);

    if (mode === "forgot-password") {
      await handleSendResetEmail(email);
      return;
    }

    if (mode === "reset-password") {
      if (!passwordStrength.isValid) {
        setError("Password must be at least 8 characters and include a capital letter, a number, and a special character.");
        return;
      }
      if (password !== confirmPassword) {
        setError("Passwords do not match. Please re-enter both fields.");
        return;
      }

      setLoading(true);
      try {
        const { error: updateError } = await supabase.auth.updateUser({
          password,
        });
        if (updateError) throw updateError;
        setNotice("Password updated! Opening your trips...");
        setPassword("");
        setConfirmPassword("");
        if (onPasswordResetComplete) {
          onPasswordResetComplete();
        }
      } catch (err) {
        setError(mapAuthError(err));
      } finally {
        setLoading(false);
      }
      return;
    }

    const cleanEmail = email.trim();
    if (!isValidEmail(cleanEmail)) {
      setError("Please enter a valid email address.");
      return;
    }

    if (mode === "signin") {
      if (!password) {
        setError("Please enter your password.");
        return;
      }
      setLoading(true);
      try {
        const { error: signInError } = await supabase.auth.signInWithPassword({
          email: cleanEmail,
          password,
        });
        if (signInError) throw signInError;
      } catch (err) {
        setError(mapAuthError(err));
        if (isUnconfirmedEmailError(err)) {
          setPendingEmail(cleanEmail);
          setCanResendUnconfirmed(true);
        }
      } finally {
        setLoading(false);
      }
      return;
    }

    // Create Account (signup)
    if (!passwordStrength.isValid) {
      setError("Password must be at least 8 characters and include a capital letter, a number, and a special character.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match. Please re-enter both fields.");
      return;
    }

    setLoading(true);
    try {
      const { data, error: signUpError } = await supabase.auth.signUp({
        email: cleanEmail,
        password,
        options: {
          emailRedirectTo: window.location.origin,
        },
      });
      if (signUpError) throw signUpError;

      // Detect existing account when Supabase email-enumeration protection hides duplicate errors
      if (
        data?.user &&
        Array.isArray(data.user.identities) &&
        data.user.identities.length === 0
      ) {
        setError("An account with this email already exists. Try signing in instead.");
        return;
      }

      if (!data?.session) {
        setPendingEmail(cleanEmail);
        setResendCooldown(RESEND_COOLDOWN_SECS);
        setPassword("");
        setConfirmPassword("");
        setMode("verify-email");
      }
    } catch (err) {
      setError(mapAuthError(err));
    } finally {
      setLoading(false);
    }
  }

  const headerCopy = {
    signin: {
      title: "Welcome back",
      subtitle: "Sign in to open your stitched trips and live backup plans.",
    },
    signup: {
      title: "Create your free account",
      subtitle: "Set up your account in seconds with just your email — zero PNR or phone required.",
    },
    "verify-email": {
      title: "Check your inbox",
      subtitle: "Confirm your email address to finish creating your TripStitch Live account.",
    },
    "forgot-password": {
      title: "Reset your password",
      subtitle: "Enter your account email and we will send you a secure password reset link.",
    },
    "reset-password": {
      title: "Set a new password",
      subtitle: "Choose a strong new password to regain access to your trips.",
    },
  }[mode] || {
    title: "Welcome back",
    subtitle: "Sign in to open your stitched trips and live backup plans.",
  };

  return (
    <div className="relative min-h-screen bg-canvas text-ink">
      {/* Top-right Persistent Theme Switch */}
      <div className="absolute right-5 top-5 z-20">
        <ThemeToggle />
      </div>

      <div className="grid min-h-screen lg:grid-cols-12">
        {/* Left Panel: Welcoming Story & Visual Connection Preview */}
        <section className="bg-route-grid relative flex flex-col justify-between border-b border-line bg-surface/75 px-6 py-8 sm:px-12 lg:col-span-7 lg:border-b-0 lg:border-r">
          <div className="flex flex-wrap items-center justify-between gap-4 pr-20 lg:pr-0">
            <div className="flex items-center gap-2.5">
              <TripStitchMark size={38} />
              <span className="text-lg font-extrabold tracking-tight text-ink">
                TripStitch <span className="text-brand">Live</span>
              </span>
            </div>

            {onBackToHome && mode !== "reset-password" && (
              <button
                type="button"
                onClick={onBackToHome}
                className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3.5 py-1.5 text-xs font-semibold text-navy transition hover:border-brand/50 hover:bg-pill"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Back to Home
              </button>
            )}
          </div>

          <div className="my-10 max-w-xl">
            <h1 className="text-3xl font-extrabold leading-tight tracking-tight text-ink sm:text-4xl">
              Travel calmly, even when your first ride runs late.
            </h1>
            <p className="mt-4 text-sm leading-relaxed text-muted sm:text-base">
              Keep your trains, flights, buses, and hotels stitched in one place. Spot tight
              connections early and get ready-to-send backup plans without ever storing your
              personal booking numbers.
            </p>

            {/* Plain-English Trust Pills */}
            <div className="mt-6 flex flex-wrap gap-2 text-xs font-semibold">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-brand/30 bg-brand/10 px-3 py-1 text-brand">
                <ShieldCheck className="h-3.5 w-3.5" />
                Booking Numbers Never Stored
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-navy-tint px-3 py-1 text-navy">
                <Clock className="h-3.5 w-3.5" />
                Real Transfer &amp; Cutoff Math
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-coral/12 px-3 py-1 text-coral">
                <Sparkles className="h-3.5 w-3.5" />
                Instant Backup Plans
              </span>
            </div>

            {/* Clean Visual Connection Preview */}
            <div className="mt-8 rounded-2xl border border-line bg-surface p-5 shadow-lg">
              <div className="flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-muted">
                <span>Sample Trip Watch</span>
                <span className="rounded-full bg-missed-tint px-2.5 py-0.5 text-missed">
                  Connection at Risk
                </span>
              </div>

              <div className="mt-4 space-y-2.5">
                <div className="flex items-center justify-between rounded-xl border border-missed/40 bg-missed-tint/45 p-3">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand/15 text-brand">
                      <TrainFront className="h-4 w-4" />
                    </div>
                    <div>
                      <div className="flex items-center gap-1.5 font-mono text-xs font-bold text-ink">
                        <span>JP</span>
                        <ArrowRight className="h-3 w-3 text-muted" />
                        <span>NDLS</span>
                        <span className="text-muted">&bull;</span>
                        <span className="text-brand">12015</span>
                      </div>
                      <p className="text-[11px] text-muted">Ajmer Shatabdi &bull; Fog delay</p>
                    </div>
                  </div>
                  <span className="rounded-lg bg-missed px-2 py-1 font-mono text-[11px] font-bold text-white">
                    +2h 15m
                  </span>
                </div>

                <div className="flex items-center justify-between rounded-lg border border-dashed border-coral bg-coral/10 px-3 py-1.5 text-[11px] font-semibold text-coral">
                  <span className="inline-flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Station to Airport + 60m check-in cutoff
                  </span>
                  <span className="font-mono font-bold">50 mins short</span>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-line bg-canvas p-3">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-navy-tint text-navy">
                      <Plane className="h-4 w-4" />
                    </div>
                    <div>
                      <div className="flex items-center gap-1.5 font-mono text-xs font-bold text-ink">
                        <span>DEL-T1</span>
                        <ArrowRight className="h-3 w-3 text-muted" />
                        <span>COK</span>
                        <span className="text-muted">&bull;</span>
                        <span className="text-brand">6E-204</span>
                      </div>
                      <p className="text-[11px] text-muted">
                        Catchable evening flights &amp; Fast Help Kit ready
                      </p>
                    </div>
                  </div>
                  <span className="rounded-lg bg-safe-tint px-2 py-1 text-[10px] font-bold text-safe">
                    Backup Ready
                  </span>
                </div>
              </div>
            </div>
          </div>

          <p className="text-xs text-muted">
            Your uploaded tickets are read in seconds and erased immediately.
          </p>
        </section>

        {/* Right Panel: Sign In / Create Account / Verification / Password Reset */}
        <section className="flex items-center justify-center px-6 py-12 lg:col-span-5">
          <div className="w-full max-w-md rounded-3xl border border-line bg-surface p-8 shadow-xl">
            <h2 className="text-2xl font-extrabold text-ink">{headerCopy.title}</h2>
            <p className="mt-1.5 text-sm text-muted">{headerCopy.subtitle}</p>

            {contextMessage && (
              <div className="mt-4 rounded-xl border border-brand/25 bg-brand/10 px-3.5 py-2.5 text-xs font-medium text-brand">
                {contextMessage}
              </div>
            )}

            {/* Mode Switch (Sign In / Create Account) */}
            {(mode === "signin" || mode === "signup") && (
              <div className="mt-6 grid grid-cols-2 rounded-xl bg-pill p-1 text-sm">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => switchMode("signin")}
                  className={`rounded-lg py-2 font-semibold transition ${
                    mode === "signin"
                      ? "bg-surface text-ink shadow-xs"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => switchMode("signup")}
                  className={`rounded-lg py-2 font-semibold transition ${
                    mode === "signup"
                      ? "bg-surface text-ink shadow-xs"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  Create Account
                </button>
              </div>
            )}

            {/* Feature-Flagged Continue with Google OAuth */}
            {GOOGLE_AUTH_ENABLED && (mode === "signin" || mode === "signup") && (
              <div className="mt-5">
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleGoogleAuth}
                  className="flex w-full items-center justify-center gap-2.5 rounded-full border border-line bg-canvas px-4 py-2.5 text-sm font-semibold text-ink shadow-2xs transition hover:border-brand/50 hover:bg-pill disabled:opacity-60"
                >
                  {oauthLoading ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <GoogleMark />
                  )}
                  Continue with Google
                </button>

                <div className="relative my-5 flex items-center justify-center">
                  <span className="w-full border-t border-line" />
                  <span className="absolute bg-surface px-3 text-[11px] font-semibold uppercase tracking-wider text-muted">
                    or continue with email
                  </span>
                </div>
              </div>
            )}

            {/* STATE A: Email Verification Sent */}
            {mode === "verify-email" && (
              <div className="mt-6 space-y-4">
                <div className="rounded-2xl border border-safe/30 bg-safe-tint/50 p-4">
                  <div className="flex items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-safe/15 text-safe">
                      <MailCheck className="h-5 w-5" />
                    </div>
                    <div className="text-xs leading-relaxed text-ink">
                      <p className="font-bold">Verification link sent</p>
                      <p className="mt-1 text-muted">
                        We emailed a confirmation link to{" "}
                        <span className="font-semibold text-ink">{pendingEmail || email}</span>.
                        Click the link in your inbox to activate your account.
                      </p>
                    </div>
                  </div>
                </div>

                {error && (
                  <div className="rounded-xl border border-missed/40 bg-missed-tint px-3.5 py-2.5 text-xs font-medium text-missed">
                    {error}
                  </div>
                )}

                {notice && (
                  <div className="rounded-xl border border-safe/35 bg-safe-tint px-3.5 py-2.5 text-xs font-medium text-safe">
                    {notice}
                  </div>
                )}

                <button
                  type="button"
                  disabled={busy || resendCooldown > 0}
                  onClick={() => handleResendVerification(pendingEmail || email)}
                  className="flex w-full items-center justify-center gap-2 rounded-full border border-line bg-canvas px-4 py-2.5 text-xs font-bold text-ink transition hover:border-brand/50 hover:bg-pill disabled:opacity-60"
                >
                  {resending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <RefreshCw className="h-3.5 w-3.5" />
                  )}
                  {resendCooldown > 0
                    ? `Resend verification email (${resendCooldown}s)`
                    : "Resend verification email"}
                </button>

                <button
                  type="button"
                  onClick={() => switchMode("signin")}
                  className="flex w-full items-center justify-center gap-1.5 rounded-full bg-coral px-5 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-coral-hover"
                >
                  Back to Sign In
                </button>
              </div>
            )}

            {/* STATE B: Forgot Password */}
            {mode === "forgot-password" && (
              <form onSubmit={handleSubmit} className="mt-6 space-y-4">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-ink">
                    Account Email Address
                  </label>
                  <div className="relative">
                    <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
                    <input
                      type="email"
                      required
                      autoComplete="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@example.com"
                      className="w-full rounded-xl border border-line bg-canvas py-2.5 pl-9 pr-3 text-sm text-ink placeholder-muted/70 focus:border-brand focus:bg-surface focus:outline-none"
                    />
                  </div>
                </div>

                {error && (
                  <div className="rounded-xl border border-missed/40 bg-missed-tint px-3.5 py-2.5 text-xs font-medium text-missed">
                    {error}
                  </div>
                )}

                {notice && (
                  <div className="flex items-start gap-2 rounded-xl border border-safe/35 bg-safe-tint px-3.5 py-2.5 text-xs font-medium text-safe">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{notice}</span>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={busy || (forgotEmailSent && resendCooldown > 0)}
                  className="flex w-full items-center justify-center gap-2 rounded-full bg-coral px-5 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-coral-hover disabled:opacity-60"
                >
                  {loading ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <KeyRound className="h-4 w-4" />
                  )}
                  {forgotEmailSent && resendCooldown > 0
                    ? `Resend Reset Link (${resendCooldown}s)`
                    : forgotEmailSent
                    ? "Resend Reset Link"
                    : "Send Password Reset Link"}
                </button>

                <button
                  type="button"
                  onClick={() => switchMode("signin")}
                  className="flex w-full items-center justify-center gap-1.5 py-1 text-xs font-semibold text-muted transition hover:text-ink"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Back to Sign In
                </button>
              </form>
            )}

            {/* STATE C: Set New Password (after clicking email recovery link) */}
            {mode === "reset-password" && (
              <form onSubmit={handleSubmit} className="mt-6 space-y-4">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-ink">
                    New Password
                  </label>
                  <div className="relative">
                    <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
                    <input
                      type={showPassword ? "text" : "password"}
                      required
                      autoComplete="new-password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="8+ chars, capital, number & special char"
                      className="w-full rounded-xl border border-line bg-canvas py-2.5 pl-9 pr-10 text-sm text-ink placeholder-muted/70 focus:border-brand focus:bg-surface focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      className="absolute right-2.5 top-2 rounded-lg p-1 text-muted hover:text-ink"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                  <PasswordRules strength={passwordStrength} />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-ink">
                    Confirm New Password
                  </label>
                  <div className="relative">
                    <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
                    <input
                      type={showConfirmPassword ? "text" : "password"}
                      required
                      autoComplete="new-password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Re-enter your new password"
                      className="w-full rounded-xl border border-line bg-canvas py-2.5 pl-9 pr-10 text-sm text-ink placeholder-muted/70 focus:border-brand focus:bg-surface focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirmPassword((prev) => !prev)}
                      aria-label={showConfirmPassword ? "Hide confirm password" : "Show confirm password"}
                      className="absolute right-2.5 top-2 rounded-lg p-1 text-muted hover:text-ink"
                    >
                      {showConfirmPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                  {confirmPassword.length > 0 && password !== confirmPassword && (
                    <p className="mt-1.5 text-[11px] font-medium text-missed">
                      Passwords do not match yet.
                    </p>
                  )}
                </div>

                {error && (
                  <div className="rounded-xl border border-missed/40 bg-missed-tint px-3.5 py-2.5 text-xs font-medium text-missed">
                    {error}
                  </div>
                )}

                {notice && (
                  <div className="rounded-xl border border-safe/35 bg-safe-tint px-3.5 py-2.5 text-xs font-medium text-safe">
                    {notice}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={busy}
                  className="flex w-full items-center justify-center gap-2 rounded-full bg-coral px-5 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-coral-hover disabled:opacity-60"
                >
                  {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                  Update Password &amp; Continue
                </button>

                {onCancelRecovery && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={onCancelRecovery}
                    className="flex w-full items-center justify-center py-1 text-xs font-semibold text-muted transition hover:text-ink"
                  >
                    Cancel &amp; Sign Out
                  </button>
                )}
              </form>
            )}

            {/* STATE D: Sign In / Create Account Form */}
            {(mode === "signin" || mode === "signup") && (
              <form onSubmit={handleSubmit} className="mt-5 space-y-4">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-ink">
                    Email Address
                  </label>
                  <div className="relative">
                    <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
                    <input
                      type="email"
                      required
                      autoComplete="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@example.com"
                      className="w-full rounded-xl border border-line bg-canvas py-2.5 pl-9 pr-3 text-sm text-ink placeholder-muted/70 focus:border-brand focus:bg-surface focus:outline-none"
                    />
                  </div>
                </div>

                <div>
                  <div className="mb-1.5 flex items-center justify-between gap-2">
                    <label className="text-xs font-semibold text-ink">Password</label>
                    {mode === "signin" && (
                      <button
                        type="button"
                        onClick={() => switchMode("forgot-password")}
                        className="text-xs font-semibold text-brand transition hover:underline"
                      >
                        Forgot password?
                      </button>
                    )}
                  </div>
                  <div className="relative">
                    <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
                    <input
                      type={showPassword ? "text" : "password"}
                      required
                      autoComplete={
                        mode === "signin" ? "current-password" : "new-password"
                      }
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder={
                        mode === "signin"
                          ? "Enter your password"
                          : "8+ chars, capital, number & special char"
                      }
                      className="w-full rounded-xl border border-line bg-canvas py-2.5 pl-9 pr-10 text-sm text-ink placeholder-muted/70 focus:border-brand focus:bg-surface focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      className="absolute right-2.5 top-2 rounded-lg p-1 text-muted hover:text-ink"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>

                  {mode === "signup" && <PasswordRules strength={passwordStrength} />}
                </div>

                {mode === "signup" && (
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-ink">
                      Confirm Password
                    </label>
                    <div className="relative">
                      <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
                      <input
                        type={showConfirmPassword ? "text" : "password"}
                        required
                        autoComplete="new-password"
                        value={confirmPassword}
                        onChange={(e) => setConfirmPassword(e.target.value)}
                        placeholder="Re-enter your password"
                        className="w-full rounded-xl border border-line bg-canvas py-2.5 pl-9 pr-10 text-sm text-ink placeholder-muted/70 focus:border-brand focus:bg-surface focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => setShowConfirmPassword((prev) => !prev)}
                        aria-label={
                          showConfirmPassword
                            ? "Hide confirm password"
                            : "Show confirm password"
                        }
                        className="absolute right-2.5 top-2 rounded-lg p-1 text-muted hover:text-ink"
                      >
                        {showConfirmPassword ? (
                          <EyeOff className="h-4 w-4" />
                        ) : (
                          <Eye className="h-4 w-4" />
                        )}
                      </button>
                    </div>
                    {confirmPassword.length > 0 && password !== confirmPassword && (
                      <p className="mt-1.5 text-[11px] font-medium text-missed">
                        Passwords do not match yet.
                      </p>
                    )}
                  </div>
                )}

                {error && (
                  <div className="space-y-2 rounded-xl border border-missed/40 bg-missed-tint px-3.5 py-2.5 text-xs font-medium text-missed">
                    <p>{error}</p>
                    {canResendUnconfirmed && (
                      <button
                        type="button"
                        disabled={busy || resendCooldown > 0}
                        onClick={() => handleResendVerification(pendingEmail || email)}
                        className="inline-flex items-center gap-1 font-bold underline hover:opacity-80 disabled:opacity-60"
                      >
                        {resendCooldown > 0
                          ? `Resend confirmation link (${resendCooldown}s)`
                          : "Resend confirmation email now"}
                      </button>
                    )}
                  </div>
                )}

                {notice && (
                  <div className="rounded-xl border border-safe/35 bg-safe-tint px-3.5 py-2.5 text-xs font-medium text-safe">
                    {notice}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={busy}
                  className="flex w-full items-center justify-center gap-2 rounded-full bg-coral px-5 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-coral-hover disabled:opacity-60"
                >
                  {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                  {mode === "signin" ? "Sign In" : "Create Account"}
                </button>
              </form>
            )}

            <div className="mt-6 rounded-xl border border-brand/20 bg-brand/8 p-3.5 text-xs leading-relaxed text-muted">
              <span className="font-semibold text-brand">Your Privacy Promise:</span> We never
              scan your inbox and never store your name, phone number, or booking code.
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}